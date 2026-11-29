from datetime import UTC, datetime, timedelta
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
from kop.application.interfaces.channels.publisher import IChannelPublisher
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
from kop.domain.entities.post_target import ExternalPostRef, PostTarget
from kop.domain.enums.delivery import SyncAction, SyncState
from kop.domain.identifiers import ChannelId, PostId, PostTargetId
from kop.domain.value_objects.channel_type import ChannelType


if TYPE_CHECKING:
    from kop.application.commands.delivery.dispatch_outbox import DispatchOutboxResponse
    from kop.application.commands.delivery.sync_post_target import SyncPostTargetResponse


_NOW: Final[datetime] = datetime(2026, 1, 1, tzinfo=UTC)
_CHANNEL_ID: Final[ChannelId] = ChannelId(UUID(int=1))
_TARGET_ID: Final[PostTargetId] = PostTargetId(UUID(int=2))


@pytest.mark.parametrize(
    ("error", "retry_seconds", "attempts"),
    [
        (ChannelTransientError(detail="timeout"), 5, 1),
        (ChannelRateLimitedError(detail="slow down", retry_after_seconds=30), 30, 0),
        (ChannelPermanentError(detail="refused"), None, 1),
    ],
)
async def test_sync_schedules_retry_by_failure_kind_and_skips_early_duplicates(
    error: ChannelError,
    retry_seconds: int | None,
    attempts: int,
) -> None:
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
    publisher.delete.side_effect = error
    registry: NonCallableMagicMock = create_autospec(IChannelRegistry, instance=True)
    registry.publisher.return_value = publisher
    scheduler: NonCallableMagicMock = create_autospec(DeliveryScheduler, instance=True)
    clock: NonCallableMagicMock = create_autospec(IClock, instance=True)
    clock.now.return_value = _NOW
    sync: SyncPostTarget = SyncPostTarget(
        target_repository=targets,
        channel_repository=channels,
        post_repository=create_autospec(IPostRepository, instance=True),
        media_repository=create_autospec(IMediaRepository, instance=True),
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


async def test_dispatch_converts_serialized_target_id_for_repository() -> None:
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
    relay: DispatchOutbox = DispatchOutbox(
        store,
        broker,
        targets,
        clock,
        create_autospec(AbstractTransactionManager, instance=True),
    )

    result: DispatchOutboxResponse = await relay.execute(DispatchOutboxRequest(batch_size=10))

    assert result.dispatched == 1
    broker.publish.assert_awaited_once_with(message)
    store.mark_dispatched.assert_awaited_once_with([message.id], _NOW)
    targets.mark_queued.assert_awaited_once_with([_TARGET_ID], _NOW)
