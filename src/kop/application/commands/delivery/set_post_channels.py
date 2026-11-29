from datetime import datetime
from typing import TYPE_CHECKING, Annotated, override

from pydantic import Field

from kop.application.dto.base import DTO
from kop.application.errors.channel import ChannelInactiveError, ChannelNotFoundError
from kop.application.errors.post import PostNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.services.access import AccessService
from kop.application.services.delivery import DeliveryScheduler
from kop.domain.entities.post import Post
from kop.domain.entities.post_target import PostTarget
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import ChannelId, PostId, PostTargetId


if TYPE_CHECKING:
    from kop.domain.entities.channel import Channel
    from kop.domain.entities.user import User


class SetPostChannelsBody(DTO):
    channel_ids: Annotated[frozenset[ChannelId], Field(max_length=32)]


class SetPostChannelsRequest(SetPostChannelsBody):
    post_id: PostId


class SetPostChannelsResponse(DTO):
    post_id: PostId
    channel_ids: frozenset[ChannelId]


class SetPostChannels(Interactor[SetPostChannelsRequest, SetPostChannelsResponse]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        post_repository: IPostRepository,
        channel_repository: IChannelRepository,
        target_repository: IPostTargetRepository,
        scheduler: DeliveryScheduler,
        id_generator: IIdGenerator[PostTargetId],
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._posts: IPostRepository = post_repository
        self._channels: IChannelRepository = channel_repository
        self._targets: IPostTargetRepository = target_repository
        self._scheduler: DeliveryScheduler = scheduler
        self._id_gen: IIdGenerator[PostTargetId] = id_generator
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: SetPostChannelsRequest) -> SetPostChannelsResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_POSTS)

        async with self._txm.transaction():
            post: Post | None = await self._posts.find_by_id(request.post_id, for_update=True)
            if post is None or post.is_deleted:
                raise PostNotFoundError(value=request.post_id)

            await self._check_channels(request.channel_ids)
            now: datetime = self._clock.now()
            await self._apply_selection(post, request.channel_ids, now)
            await self._scheduler.reconcile_post(post, now)

        return SetPostChannelsResponse(post_id=post.id, channel_ids=request.channel_ids)

    async def _check_channels(self, channel_ids: frozenset[ChannelId]) -> None:
        channels: dict[ChannelId, Channel] = await self._channels.find_many(channel_ids)
        for channel_id in channel_ids:
            channel: Channel | None = channels.get(channel_id)
            if channel is None:
                raise ChannelNotFoundError(value=channel_id)
            if not channel.is_active:
                raise ChannelInactiveError(title=channel.title)

    async def _apply_selection(
        self,
        post: Post,
        channel_ids: frozenset[ChannelId],
        now: datetime,
    ) -> None:
        targets: list[PostTarget] = await self._targets.list_for_post(post.id, for_update=True)
        existing: dict[ChannelId, PostTarget] = {target.channel_id: target for target in targets}

        for channel_id, target in existing.items():
            if channel_id in channel_ids:
                target.select(now)
            else:
                target.deselect(now)
            await self._targets.update(target)

        for channel_id in channel_ids - existing.keys():
            new_target = PostTarget(
                id=self._id_gen.generate(),
                post_id=post.id,
                channel_id=channel_id,
                external_meta={},
                updated_at=now,
            )
            await self._targets.add(new_target)
