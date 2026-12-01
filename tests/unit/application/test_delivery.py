# --- UNIT: Delivery synchronization and outbox dispatch ---------------------

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import partial
from typing import TYPE_CHECKING, Final
from unittest.mock import NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest

from kop.application.commands.delivery.dispatch_outbox import (
    DispatchOutbox,
    DispatchOutboxRequest,
)
from kop.application.commands.delivery.sync_post_target import (
    SyncPostTarget,
    SyncPostTargetRequest,
)
from kop.application.errors.channel import (
    ChannelError,
    ChannelPermanentError,
    ChannelRateLimitedError,
    ChannelTransientError,
)
from kop.application.interfaces.channels.credentials import IChannelCredentialsStore
from kop.application.interfaces.channels.publisher import (
    EditResult,
    IChannelPublisher,
    PostSnapshot,
    PublishResult,
)
from kop.application.interfaces.channels.registry import IChannelRegistry
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.messaging.outbox import (
    ClaimedMessage,
    IOutboxRelayStore,
    OutboxMessageId,
    RoutingKey,
)
from kop.application.interfaces.messaging.task_broker import ITaskBroker
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.services.delivery import TARGET_ID_KEY, DeliveryScheduler
from kop.application.services.retry_policy import RetryPolicy
from kop.domain.entities.channel import Channel, ChannelDestination
from kop.domain.entities.post import Post
from kop.domain.entities.post_target import ExternalPostRef, PostTarget
from kop.domain.enums.delivery import DesiredPresence, SyncAction, SyncState
from kop.domain.identifiers import ChannelId, PostId, PostTargetId, UserId
from kop.domain.value_objects.channel_type import ChannelType
from kop.domain.value_objects.content import PostContent
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


if TYPE_CHECKING:
    from kop.application.commands.delivery.dispatch_outbox import DispatchOutboxResponse
    from kop.application.commands.delivery.sync_post_target import SyncPostTargetResponse


_NOW: Final[datetime] = datetime(2026, 1, 1, tzinfo=UTC)
_CHANNEL_ID: Final[ChannelId] = ChannelId(UUID(int=1))
_TARGET_ID: Final[PostTargetId] = PostTargetId(UUID(int=2))


@dataclass
class DeliveryScenario:
    sync: SyncPostTarget
    target: PostTarget
    channel: Channel
    posts: NonCallableMagicMock
    publisher: NonCallableMagicMock
    registry: NonCallableMagicMock
    scheduler: NonCallableMagicMock


@pytest.fixture
def scenario() -> DeliveryScenario:
    target: PostTarget = PostTarget(
        id=_TARGET_ID,
        post_id=PostId(UUID(int=3)),
        channel_id=_CHANNEL_ID,
        external_id=ExternalPostRef("remote-post"),
        external_meta={},
        sync_state=SyncState.PENDING,
        updated_at=_NOW,
    )
    channel: Channel = Channel(
        id=_CHANNEL_ID,
        destination=ChannelDestination("example"),
        type=ChannelType(value="telegram"),
        title="Example",
        created_at=_NOW,
        updated_at=_NOW,
    )
    targets: NonCallableMagicMock = create_autospec(IPostTargetRepository, instance=True)
    targets.find_by_id.return_value = target
    channels: NonCallableMagicMock = create_autospec(IChannelRepository, instance=True)
    channels.find_by_id.return_value = channel
    credentials: NonCallableMagicMock = create_autospec(IChannelCredentialsStore, instance=True)
    credentials.load.return_value = {}
    publisher: NonCallableMagicMock = create_autospec(IChannelPublisher, instance=True)
    registry: NonCallableMagicMock = create_autospec(IChannelRegistry, instance=True)
    registry.publisher.return_value = publisher
    scheduler: NonCallableMagicMock = create_autospec(DeliveryScheduler, instance=True)
    clock: NonCallableMagicMock = create_autospec(IClock, instance=True)
    clock.now.return_value = _NOW
    posts: NonCallableMagicMock = create_autospec(IPostRepository, instance=True)
    media: NonCallableMagicMock = create_autospec(IMediaRepository, instance=True)
    media.find_many.return_value = {}
    sync: SyncPostTarget = SyncPostTarget(
        target_repository=targets,
        channel_repository=channels,
        post_repository=posts,
        media_repository=media,
        credentials_store=credentials,
        registry=registry,
        scheduler=scheduler,
        retry_policy=RetryPolicy(
            max_attempts=3,
            base_delay=timedelta(seconds=10),
            max_delay=timedelta(seconds=30),
        ),
        jitter=lambda: 0.5,
        clock=clock,
        transaction_manager=create_autospec(AbstractTransactionManager, instance=True),
    )
    return DeliveryScenario(sync, target, channel, posts, publisher, registry, scheduler)


# UNIT-03
@pytest.mark.parametrize(
    ("error", "retry_seconds", "attempts"),
    [
        pytest.param(ChannelTransientError(detail="timeout"), 5, 1, id="transient"),
        pytest.param(
            ChannelRateLimitedError(detail="slow down", retry_after_seconds=30),
            30,
            0,
            id="rate-limited",
        ),
        pytest.param(ChannelPermanentError(detail="refused"), None, 1, id="permanent"),
    ],
)
async def test_sync_schedules_retry_by_failure_kind_and_skips_early_duplicates(
    scenario: DeliveryScenario,
    error: ChannelError,
    retry_seconds: int | None,
    attempts: int,
) -> None:
    sync: SyncPostTarget
    target: PostTarget
    channel: Channel
    sync, target, channel = scenario.sync, scenario.target, scenario.channel
    publisher: NonCallableMagicMock
    scheduler: NonCallableMagicMock
    publisher, scheduler = scenario.publisher, scenario.scheduler
    publisher.delete.side_effect = error
    request: SyncPostTargetRequest = SyncPostTargetRequest(target_id=_TARGET_ID)

    result: SyncPostTargetResponse = await sync.execute(request)

    assert result.action is SyncAction.DELETE
    assert result.succeeded is False
    assert target.attempts == attempts

    if retry_seconds is None:
        assert target.sync_state is SyncState.NEEDS_REVIEW
        assert target.next_retry_at is None
        scheduler.enqueue.assert_not_awaited()
    else:
        retry_at: datetime = _NOW + timedelta(seconds=retry_seconds)
        assert target.sync_state is SyncState.FAILED
        assert target.next_retry_at == retry_at
        scheduler.enqueue.assert_awaited_once_with(target, channel, at=retry_at)

    duplicate: SyncPostTargetResponse = await sync.execute(request)

    assert duplicate.action is None

    publisher.delete.assert_awaited_once()


# UNIT-04
@pytest.mark.parametrize(
    "fails", [pytest.param(False, id="confirmed"), pytest.param(True, id="broker-refuses")]
)
async def test_dispatch_converts_serialized_target_id_for_repository(fails: bool) -> None:
    message: ClaimedMessage = ClaimedMessage(
        id=OutboxMessageId(UUID(int=3)),
        routing_key=RoutingKey("telegram"),
        payload={TARGET_ID_KEY: str(_TARGET_ID)},
        available_at=_NOW,
    )
    store: NonCallableMagicMock = create_autospec(IOutboxRelayStore, instance=True)
    store.claim.return_value = [message]
    broker: NonCallableMagicMock = create_autospec(ITaskBroker, instance=True)
    targets: NonCallableMagicMock = create_autospec(IPostTargetRepository, instance=True)
    clock: NonCallableMagicMock = create_autospec(IClock, instance=True)
    clock.now.return_value = _NOW
    tx: NonCallableMagicMock = create_autospec(AbstractTransactionManager, instance=True)
    tx.transaction.side_effect = partial(AbstractTransactionManager.transaction, tx)
    relay: DispatchOutbox = DispatchOutbox(
        store,
        broker,
        targets,
        clock,
        tx,
    )

    if fails:
        broker.publish.side_effect = RuntimeError("broker unavailable")
        with pytest.raises(RuntimeError, match="broker unavailable"):
            await relay.execute(DispatchOutboxRequest(batch_size=10))
        broker.publish.assert_awaited_once_with(message)
        store.mark_dispatched.assert_not_awaited()
        targets.mark_queued.assert_not_awaited()
        tx.commit.assert_not_awaited()
        tx.rollback.assert_awaited_once()
        return

    result: DispatchOutboxResponse = await relay.execute(DispatchOutboxRequest(batch_size=10))

    assert result.dispatched == 1

    broker.publish.assert_awaited_once_with(message)
    store.mark_dispatched.assert_awaited_once_with([message.id], _NOW)
    targets.mark_queued.assert_awaited_once_with([_TARGET_ID], _NOW)


# UNIT-01
@pytest.mark.parametrize(
    "operation",
    [
        pytest.param("publish", id="publish"),
        pytest.param("edit", id="edit"),
        pytest.param("delete", id="delete"),
        pytest.param("changed-in-flight", id="follow-up-on-new-revision"),
    ],
)
async def test_sync_records_remote_state_and_enqueues_a_newer_revision(
    scenario: DeliveryScenario,
    operation: str,
) -> None:
    target: PostTarget
    publisher: NonCallableMagicMock
    target, publisher = scenario.target, scenario.publisher
    post: Post = Post(
        id=target.post_id,
        author_id=UserId(UUID(int=4)),
        updated_by=UserId(UUID(int=4)),
        title=PostTitle(value="Blog entry"),
        slug=Slug(value="blog-entry"),
        content=PostContent(blocks=()),
        revision=2,
        created_at=_NOW,
        updated_at=_NOW,
    )
    scenario.posts.find_by_id.return_value = post
    new_meta: dict[str, object] = {"message_ids": [99]}
    remote_id: ExternalPostRef = ExternalPostRef("remote-post")
    url: str = "https://example.test/99"
    target.external_url = url
    if operation != "delete":
        target.desired = DesiredPresence.PRESENT
        target.desired_revision = post.revision
        target.published_revision = 1

    async def publish(_context: object, snapshot: PostSnapshot) -> PublishResult:
        assert (snapshot.post_id, snapshot.revision) == (post.id, 2)
        if operation == "changed-in-flight":
            target.desired_revision = 3
        return PublishResult(external_id=remote_id, external_url=url, meta=new_meta)

    if operation in {"publish", "changed-in-flight"}:
        target.external_id = None
        target.external_url = None
        target.published_revision = None
        publisher.publish.side_effect = publish
    publisher.edit.return_value = EditResult(meta=new_meta)

    result: SyncPostTargetResponse = await scenario.sync.execute(
        SyncPostTargetRequest(target_id=target.id)
    )

    assert result.succeeded
    action: SyncAction = (
        SyncAction.PUBLISH if operation == "changed-in-flight" else SyncAction(operation)
    )
    assert result.action is action

    getattr(publisher, action.value).assert_awaited_once()
    if action is SyncAction.DELETE:
        assert (target.external_id, target.external_url, target.published_revision) == (
            None,
            None,
            None,
        )
        assert target.external_meta == {}
    else:
        assert (target.external_id, target.external_url) == (remote_id, url)
        assert target.published_revision == 2
        assert target.external_meta == new_meta
    if operation == "changed-in-flight":
        assert target.desired_revision == 3
        assert target.sync_state is SyncState.PENDING
        scenario.scheduler.enqueue.assert_awaited_once_with(target, scenario.channel, at=_NOW)
    else:
        assert target.sync_state is SyncState.SYNCED
        scenario.scheduler.enqueue.assert_not_awaited()


# UNIT-02
@pytest.mark.parametrize(
    "active",
    [
        pytest.param(False, id="disabled-channel"),
        pytest.param(True, id="missing-post"),
    ],
)
async def test_unavailable_channel_or_content_marks_target_for_review_without_publishing(
    scenario: DeliveryScenario,
    active: bool,
) -> None:
    target: PostTarget = scenario.target
    scenario.channel.is_active = active
    target.external_id = None
    target.desired = DesiredPresence.PRESENT
    target.desired_revision = 1
    scenario.posts.find_by_id.return_value = None

    result: SyncPostTargetResponse = await scenario.sync.execute(
        SyncPostTargetRequest(target_id=target.id)
    )

    assert result.action is None
    assert target.sync_state is SyncState.NEEDS_REVIEW
    assert target.last_error is not None
    assert ("post no longer exists" if active else "channel is disabled") in target.last_error
    assert scenario.posts.find_by_id.await_count == int(active)
    scenario.registry.publisher.assert_not_called()
    scenario.scheduler.enqueue.assert_not_awaited()


# UNIT-03
async def test_final_transient_failure_requires_review_without_automatic_retry(
    scenario: DeliveryScenario,
) -> None:
    target: PostTarget = scenario.target
    target.attempts = 2
    scenario.publisher.delete.side_effect = ChannelTransientError(detail="temporarily unavailable")
    result: SyncPostTargetResponse = await scenario.sync.execute(
        SyncPostTargetRequest(target_id=target.id)
    )

    assert not result.succeeded
    assert target.attempts == 3
    assert target.sync_state is SyncState.NEEDS_REVIEW
    assert target.next_retry_at is None
    scenario.scheduler.enqueue.assert_not_awaited()
