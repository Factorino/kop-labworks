from datetime import datetime
from typing import TYPE_CHECKING

from kop.application.interfaces.messaging.outbox import IOutbox, OutboxMessage, RoutingKey
from kop.application.interfaces.notifications.event_notifier import (
    AdminEvent,
    AdminEventType,
    IEventNotifier,
)
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.domain.entities.channel import Channel
from kop.domain.entities.post import Post
from kop.domain.entities.post_target import PostTarget


if TYPE_CHECKING:
    from collections.abc import Mapping

    from kop.domain.identifiers import ChannelId


TARGET_ID_KEY: str = "target_id"


class DeliveryScheduler:
    """Turns changes to a post into sync tasks for its channels.

    Every use case that changes what a reader may see — publishing, editing a
    published post, taking it down — ends by asking this class to reconcile.
    It writes to the outbox inside the caller's transaction and never talks to
    a channel itself.
    """

    def __init__(
        self,
        target_repository: IPostTargetRepository,
        channel_repository: IChannelRepository,
        outbox: IOutbox,
        notifier: IEventNotifier,
    ) -> None:
        self._targets: IPostTargetRepository = target_repository
        self._channels: IChannelRepository = channel_repository
        self._outbox: IOutbox = outbox
        self._notifier: IEventNotifier = notifier

    async def reconcile_post(self, post: Post, now: datetime) -> None:
        targets: list[PostTarget] = await self._targets.list_for_post(post.id, for_update=True)
        if not targets:
            return

        channel_ids: set[ChannelId] = {target.channel_id for target in targets}
        channels: Mapping[ChannelId, Channel] = await self._channels.find_many(channel_ids)
        for target in targets:
            needs_task: bool = target.follow(
                public=post.is_public, revision=post.revision, now=now
            )
            await self._targets.update(target)
            if needs_task:
                await self.enqueue(target, channels[target.channel_id], at=now)

    async def enqueue(self, target: PostTarget, channel: Channel, *, at: datetime) -> None:
        message = OutboxMessage(
            routing_key=RoutingKey(str(channel.type)),
            payload={TARGET_ID_KEY: str(target.id)},
            available_at=at,
        )
        await self._outbox.add(message)
        await self.announce(target)

    async def announce_post(self, post: Post) -> None:
        event = AdminEvent(type=AdminEventType.POST_CHANGED, post_id=post.id)
        await self._notifier.notify(event)

    async def announce(self, target: PostTarget) -> None:
        event = AdminEvent(
            type=AdminEventType.DELIVERY_CHANGED,
            post_id=target.post_id,
            target_id=target.id,
        )
        await self._notifier.notify(event)
