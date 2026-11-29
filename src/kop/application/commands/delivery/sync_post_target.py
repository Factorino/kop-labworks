from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Final, override

from kop.application.dto.base import DTO
from kop.application.errors.channel import (
    ChannelError,
    ChannelPermanentError,
    ChannelRateLimitedError,
    ChannelTransientError,
)
from kop.application.interfaces.channels.credentials import IChannelCredentialsStore
from kop.application.interfaces.channels.publisher import (
    ChannelContext,
    EditResult,
    ExternalRef,
    IChannelPublisher,
    MediaFile,
    PostSnapshot,
    PublishResult,
)
from kop.application.interfaces.channels.registry import IChannelRegistry
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.services.delivery import DeliveryScheduler
from kop.application.services.retry_policy import RetryPolicy
from kop.domain.entities.channel import Channel
from kop.domain.entities.post_target import ExternalPostRef, PostTarget
from kop.domain.enums.delivery import SyncAction, SyncState
from kop.domain.identifiers import PostTargetId


if TYPE_CHECKING:
    from kop.domain.entities.media_asset import MediaAsset
    from kop.domain.entities.post import Post
    from kop.domain.identifiers import MediaId


class SyncPostTargetRequest(DTO):
    target_id: PostTargetId


class SyncPostTargetResponse(DTO):
    target_id: PostTargetId
    action: SyncAction | None
    succeeded: bool


class SyncPostTarget(Interactor[SyncPostTargetRequest, SyncPostTargetResponse]):
    """Bring one post in one channel in line with what is wanted.

    Three steps, deliberately apart:

    1. A short transaction locks the target, decides what to do and marks it
       in flight. A task for a target that is not waiting for one — a duplicate
       from at-least-once delivery — stops here.
    2. The channel's API is called with no transaction open.
    3. A second short transaction records the result, schedules a retry or a
       follow-up, and announces the change.
    """

    def __init__(
        self,
        *,
        target_repository: IPostTargetRepository,
        channel_repository: IChannelRepository,
        post_repository: IPostRepository,
        media_repository: IMediaRepository,
        credentials_store: IChannelCredentialsStore,
        registry: IChannelRegistry,
        scheduler: DeliveryScheduler,
        retry_policy: RetryPolicy,
        jitter: Callable[[], float],
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._targets: IPostTargetRepository = target_repository
        self._channels: IChannelRepository = channel_repository
        self._posts: IPostRepository = post_repository
        self._media: IMediaRepository = media_repository
        self._credentials: IChannelCredentialsStore = credentials_store
        self._registry: IChannelRegistry = registry
        self._scheduler: DeliveryScheduler = scheduler
        self._retry_policy: RetryPolicy = retry_policy
        self._jitter: Callable[[], float] = jitter
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: SyncPostTargetRequest) -> SyncPostTargetResponse:
        job: _Job | None = await self._begin(request.target_id)
        if job is None:
            return SyncPostTargetResponse(target_id=request.target_id, action=None, succeeded=True)

        try:
            outcome: _Outcome = await self._call(job)
        except ChannelError as error:
            await self._record_failure(job, error)
            return SyncPostTargetResponse(
                target_id=job.target_id,
                action=job.action,
                succeeded=False,
            )

        await self._record_success(job, outcome)
        return SyncPostTargetResponse(target_id=job.target_id, action=job.action, succeeded=True)

    async def _begin(self, target_id: PostTargetId) -> "_Job | None":
        async with self._txm.transaction():
            target: PostTarget | None = await self._targets.find_by_id(target_id, for_update=True)
            if target is None or not target.can_start:
                _logger.info("delivery.task_skipped", extra={"target_id": str(target_id)})
                return None

            now: datetime = self._clock.now()
            if target.next_retry_at is not None and target.next_retry_at > now:
                return None

            action: SyncAction | None = target.next_action
            if action is None:
                target.settle(now)
                await self._save(target)
                return None

            channel: Channel | None = await self._channels.find_by_id(target.channel_id)
            if channel is None or not channel.is_active:
                target.start(now)
                target.fail("The channel is disabled or no longer exists", now, retry_at=None)
                await self._save(target)
                return None

            snapshot: PostSnapshot | None = None
            if action is not SyncAction.DELETE:
                snapshot = await self._snapshot(target)
                if snapshot is None:
                    target.start(now)
                    target.fail("The post no longer exists", now, retry_at=None)
                    await self._save(target)
                    return None

            ref: ExternalRef | None = None
            if target.external_id is not None:
                ref = ExternalRef(external_id=target.external_id, meta=target.external_meta)

            credentials: Mapping[str, str] = await self._credentials.load(channel.id)
            context = ChannelContext(
                channel_id=channel.id,
                destination=channel.destination,
                credentials=credentials,
            )

            target.start(now)
            await self._save(target)

        _logger.info("delivery.started", extra={"target_id": str(target_id), "action": action})
        return _Job(
            target_id=target_id,
            started_at=now,
            action=action,
            channel=channel,
            context=context,
            snapshot=snapshot,
            ref=ref,
        )

    async def _snapshot(self, target: PostTarget) -> PostSnapshot | None:
        post: Post | None = await self._posts.find_by_id(target.post_id)
        if post is None:
            return None

        assets: Mapping[MediaId, MediaAsset] = await self._media.find_many(
            post.content.media_ids,
        )
        media: dict[MediaId, MediaFile] = {
            media_id: MediaFile(
                storage_key=asset.storage_key,
                mime_type=asset.format.mime_type,
                filename=asset.original_filename,
            )
            for media_id, asset in assets.items()
        }
        return PostSnapshot(
            post_id=post.id,
            title=post.title.value,
            slug=post.slug.value,
            revision=post.revision,
            content=post.content,
            media=media,
        )

    async def _call(self, job: "_Job") -> "_Outcome":
        publisher: IChannelPublisher = self._registry.publisher(job.channel.type)

        match job.action:
            case SyncAction.PUBLISH if job.snapshot is not None:
                published: PublishResult = await publisher.publish(job.context, job.snapshot)
                return _Outcome(
                    revision=job.snapshot.revision,
                    external_id=published.external_id,
                    external_url=published.external_url,
                    meta=published.meta,
                )
            case SyncAction.EDIT if job.snapshot is not None and job.ref is not None:
                edited: EditResult = await publisher.edit(job.context, job.snapshot, job.ref)
                return _Outcome(revision=job.snapshot.revision, meta=edited.meta)
            case SyncAction.DELETE if job.ref is not None:
                await publisher.delete(job.context, job.ref)
                return _Outcome(revision=0)
            case _:
                raise ChannelPermanentError(detail=f"inconsistent state for {job.action}")

    async def _record_success(self, job: "_Job", outcome: "_Outcome") -> None:
        async with self._txm.transaction():
            target: PostTarget | None = await self._targets.find_by_id(
                job.target_id,
                for_update=True,
            )
            if target is None or target.sync_state not in {
                SyncState.IN_FLIGHT,
                SyncState.NEEDS_REVIEW,
            }:
                return
            if (
                target.sync_state is SyncState.IN_FLIGHT
                and target.in_flight_since != job.started_at
            ):
                return

            now: datetime = self._clock.now()
            follow_up: bool = target.complete(
                job.action,
                now,
                revision=outcome.revision,
                external_id=outcome.external_id,
                external_url=outcome.external_url,
                external_meta=outcome.meta,
            )
            await self._targets.update(target)
            if follow_up:
                await self._scheduler.enqueue(target, job.channel, at=now)
            else:
                await self._scheduler.announce(target)

        _logger.info(
            "delivery.completed",
            extra={"target_id": str(job.target_id), "action": job.action, "follow_up": follow_up},
        )

    async def _record_failure(self, job: "_Job", error: ChannelError) -> None:
        async with self._txm.transaction():
            target: PostTarget | None = await self._targets.find_by_id(
                job.target_id,
                for_update=True,
            )
            if (
                target is None
                or target.sync_state is not SyncState.IN_FLIGHT
                or target.in_flight_since != job.started_at
            ):
                return

            now: datetime = self._clock.now()
            retry_at: datetime | None = self._retry_at(target, error, now)
            error_message: str = str(error)[:_MAX_ERROR_LENGTH]
            target.fail(
                error_message,
                now,
                retry_at=retry_at,
                count_attempt=not isinstance(error, ChannelRateLimitedError),
            )
            await self._targets.update(target)
            if retry_at is not None:
                await self._scheduler.enqueue(target, job.channel, at=retry_at)
            else:
                await self._scheduler.announce(target)

        _logger.warning(
            "delivery.failed",
            extra={
                "target_id": str(job.target_id),
                "action": job.action,
                "code": error.code,
                "retry_at": retry_at.isoformat() if retry_at is not None else None,
            },
        )

    def _retry_at(self, target: PostTarget, error: ChannelError, now: datetime) -> datetime | None:
        if isinstance(error, ChannelRateLimitedError):
            return now + timedelta(seconds=error.retry_after_seconds)
        if isinstance(error, ChannelTransientError):
            delay: timedelta | None = self._retry_policy.delay(target.attempts, self._jitter())
            return None if delay is None else now + delay
        return None

    async def _save(self, target: PostTarget) -> None:
        await self._targets.update(target)
        await self._scheduler.announce(target)


_logger: logging.Logger = logging.getLogger(__name__)
_MAX_ERROR_LENGTH: Final[int] = 1000


@dataclass(frozen=True, slots=True, kw_only=True)
class _Job:
    target_id: PostTargetId
    started_at: datetime
    action: SyncAction
    channel: Channel
    context: ChannelContext
    snapshot: PostSnapshot | None
    ref: ExternalRef | None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Outcome:
    revision: int
    external_id: ExternalPostRef | None = None
    external_url: str | None = None
    meta: dict[str, object] | None = None
