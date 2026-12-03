# --- UNIT: Channel configuration, assignments, and delivery recovery --------

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Final
from unittest.mock import NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest

from kop.application.commands.channels.create_channel import (
    CreateChannel,
    CreateChannelRequest,
    CreateChannelResponse,
)
from kop.application.commands.channels.delete_channel import DeleteChannel, DeleteChannelRequest
from kop.application.commands.channels.update_channel import UpdateChannel, UpdateChannelRequest
from kop.application.commands.delivery.reap_stuck_deliveries import (
    ReapStuckDeliveries,
    ReapStuckDeliveriesRequest,
    ReapStuckDeliveriesResponse,
)
from kop.application.commands.delivery.retry_delivery import (
    RetryDelivery,
    RetryDeliveryRequest,
    RetryDeliveryResponse,
)
from kop.application.commands.delivery.set_post_channels import (
    SetPostChannels,
    SetPostChannelsRequest,
    SetPostChannelsResponse,
)
from kop.application.errors.channel import (
    ChannelAlreadyExistsError,
    ChannelInactiveError,
    PostTargetNotFoundError,
)
from kop.application.interfaces.channels.credentials import IChannelCredentialsStore
from kop.application.interfaces.channels.publisher import (
    ChannelContext,
    ChannelInfo,
    IChannelPublisher,
)
from kop.application.interfaces.channels.registry import IChannelRegistry
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.messaging.outbox import IOutbox, OutboxMessage, RoutingKey
from kop.application.interfaces.notifications.event_notifier import AdminEventType, IEventNotifier
from kop.application.interfaces.readers.channel import IChannelReader
from kop.application.interfaces.readers.delivery import IDeliveryReader
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.queries.channels.list_channels import ListChannels, ListChannelsResponse
from kop.application.queries.delivery.authorize_event_stream import AuthorizeEventStream
from kop.application.queries.delivery.get_post_delivery import (
    GetPostDelivery,
    GetPostDeliveryRequest,
)
from kop.application.services.access import AccessService
from kop.application.services.delivery import TARGET_ID_KEY, DeliveryScheduler
from kop.domain.entities.channel import Channel, ChannelDestination
from kop.domain.entities.post import Post
from kop.domain.entities.post_target import PostTarget
from kop.domain.entities.user import User
from kop.domain.enums.delivery import DesiredPresence, SyncState
from kop.domain.enums.post_status import PostStatus
from kop.domain.errors.delivery import DeliveryStateError
from kop.domain.identifiers import ChannelId, PostId, PostTargetId
from kop.domain.value_objects.channel_type import ChannelType
from kop.domain.value_objects.content import PostContent
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


if TYPE_CHECKING:
    from kop.application.dto.views.channel import ChannelView


_CHANNEL_ID: Final[ChannelId] = ChannelId(UUID(int=40))
_POST_ID: Final[PostId] = PostId(UUID(int=41))
_TARGET_ID: Final[PostTargetId] = PostTargetId(UUID(int=42))


# UNIT-68
async def test_channel_creation_and_update_verify_credentials_for_the_same_channel(
    access: AccessService,
    identity: NonCallableMagicMock,
    clock: NonCallableMagicMock,
    transaction_manager: AbstractTransactionManager,
) -> None:
    channels: NonCallableMagicMock = create_autospec(IChannelRepository, instance=True)
    channels.exists.side_effect = [False, True]
    credentials: NonCallableMagicMock = create_autospec(IChannelCredentialsStore, instance=True)
    publisher: NonCallableMagicMock = create_autospec(IChannelPublisher, instance=True)
    publisher.verify.return_value = ChannelInfo(title="Remote channel")
    registry: NonCallableMagicMock = create_autospec(IChannelRegistry, instance=True)
    registry.publisher.return_value = publisher
    ids: NonCallableMagicMock = create_autospec(IIdGenerator, instance=True)
    ids.generate.return_value = _CHANNEL_ID
    create: CreateChannel = CreateChannel(
        access=access,
        identity_provider=identity,
        channel_repository=channels,
        credentials_store=credentials,
        registry=registry,
        id_generator=ids,
        clock=clock,
        transaction_manager=transaction_manager,
    )
    request: CreateChannelRequest = CreateChannelRequest(
        type=" Telegram ",
        destination=" example ",
        credentials={"token": "test-token"},
    )

    result: CreateChannelResponse = await create.execute(request)

    assert (result.channel.title, result.channel.id) == ("Remote channel", _CHANNEL_ID)

    publisher.verify.assert_awaited_once_with(
        ChannelContext(
            channel_id=_CHANNEL_ID,
            destination=ChannelDestination("example"),
            credentials=request.credentials,
        ),
    )
    credentials.save.assert_awaited_once_with(_CHANNEL_ID, request.credentials)

    with pytest.raises(ChannelAlreadyExistsError):
        await create.execute(request)
    channels.add.assert_awaited_once()

    channel: Channel = channels.add.await_args.args[0]
    channels.find_by_id.return_value = channel
    update: UpdateChannel = UpdateChannel(
        access=access,
        identity_provider=identity,
        channel_repository=channels,
        credentials_store=credentials,
        registry=registry,
        clock=clock,
        transaction_manager=transaction_manager,
    )
    changes: UpdateChannelRequest = UpdateChannelRequest(
        channel_id=_CHANNEL_ID,
        title="Local name",
        is_active=False,
        credentials={"token": "rotated-token"},
    )
    view: ChannelView = (await update.execute(changes)).channel

    assert (view.title, view.is_active) == ("Local name", False)
    credentials.save.assert_awaited_with(_CHANNEL_ID, changes.credentials)
    assert publisher.verify.await_count == 2

    reader: NonCallableMagicMock = create_autospec(IChannelReader, instance=True)
    reader.list_all.return_value = (view,)
    listing: ListChannelsResponse = await ListChannels(access, identity, reader).execute()
    assert listing.channels == (view,)


# UNIT-120
@pytest.mark.parametrize("present", [True, False], ids=("existing-channel", "missing-channel"))
async def test_delete_channel_passes_loaded_aggregate_and_skips_missing_channel(
    access: AccessService,
    identity: NonCallableMagicMock,
    now: datetime,
    present: bool,
) -> None:
    channel: Channel = Channel(
        id=_CHANNEL_ID,
        type=ChannelType(value="telegram"),
        title="Local channel",
        destination=ChannelDestination("@local"),
        created_at=now,
        updated_at=now,
    )
    channels: NonCallableMagicMock = create_autospec(IChannelRepository, instance=True)
    channels.find_by_id.return_value = channel if present else None
    transactions: NonCallableMagicMock = create_autospec(AbstractTransactionManager, instance=True)
    command: DeleteChannel = DeleteChannel(
        access=access,
        identity_provider=identity,
        channel_repository=channels,
        transaction_manager=transactions,
    )

    await command.execute(DeleteChannelRequest(channel_id=_CHANNEL_ID))

    channels.find_by_id.assert_awaited_once_with(_CHANNEL_ID)
    if present:
        channels.delete.assert_awaited_once_with(channel)
        assert channels.delete.await_args.args[0] is channel
        transactions.commit.assert_awaited_once_with()
    else:
        channels.delete.assert_not_awaited()
        transactions.commit.assert_not_awaited()


# UNIT-69
async def test_selecting_a_channel_creates_a_target_and_schedules_delivery(
    *,
    access: AccessService,
    identity: NonCallableMagicMock,
    administrator: User,
    clock: NonCallableMagicMock,
    now: datetime,
    transaction_manager: AbstractTransactionManager,
) -> None:
    post: Post = Post(
        id=_POST_ID,
        title=PostTitle(value="A post"),
        slug=Slug(value="a-post"),
        content=PostContent(),
        status=PostStatus.PUBLISHED,
        author_id=administrator.id,
        updated_by=administrator.id,
        created_at=now,
        updated_at=now,
    )
    channel: Channel = Channel(
        id=_CHANNEL_ID,
        type=ChannelType(value="telegram"),
        title="Remote",
        destination=ChannelDestination("example"),
        created_at=now,
        updated_at=now,
    )
    posts: NonCallableMagicMock = create_autospec(IPostRepository, instance=True)
    posts.find_by_id.return_value = post
    channels: NonCallableMagicMock = create_autospec(IChannelRepository, instance=True)
    channels.find_many.return_value = {_CHANNEL_ID: channel}
    channels.find_by_id.return_value = channel
    active_targets: list[PostTarget] = []

    async def add_target(target: PostTarget) -> None:
        active_targets.append(target)

    targets: NonCallableMagicMock = create_autospec(IPostTargetRepository, instance=True)
    targets.list_for_post.return_value = active_targets
    targets.add.side_effect = add_target
    outbox: NonCallableMagicMock = create_autospec(IOutbox, instance=True)
    notifier: NonCallableMagicMock = create_autospec(IEventNotifier, instance=True)
    scheduler: DeliveryScheduler = DeliveryScheduler(targets, channels, outbox, notifier)
    ids: NonCallableMagicMock = create_autospec(IIdGenerator, instance=True)
    ids.generate.return_value = _TARGET_ID
    select: SetPostChannels = SetPostChannels(
        access=access,
        identity_provider=identity,
        post_repository=posts,
        channel_repository=channels,
        target_repository=targets,
        scheduler=scheduler,
        id_generator=ids,
        clock=clock,
        transaction_manager=transaction_manager,
    )
    request: SetPostChannelsRequest = SetPostChannelsRequest(
        post_id=_POST_ID, channel_ids=frozenset({_CHANNEL_ID})
    )

    result: SetPostChannelsResponse = await select.execute(request)

    assert result.channel_ids == request.channel_ids

    target: PostTarget = active_targets[0]
    assert (target.sync_state, target.desired) == (SyncState.PENDING, DesiredPresence.PRESENT)
    assert target.desired_revision == post.revision

    outbox.add.assert_awaited_once_with(
        OutboxMessage(
            routing_key=RoutingKey("telegram"),
            payload={TARGET_ID_KEY: str(_TARGET_ID)},
            available_at=now,
        ),
    )
    assert notifier.notify.await_args.args[0].type is AdminEventType.DELIVERY_CHANGED

    channel.deactivate(now)
    with pytest.raises(ChannelInactiveError):
        await select.execute(request)
    outbox.add.assert_awaited_once()

    await select.execute(SetPostChannelsRequest(post_id=_POST_ID, channel_ids=frozenset()))
    assert not target.selected
    assert target.desired is DesiredPresence.ABSENT

    targets.add.assert_awaited_once()

    reader: NonCallableMagicMock = create_autospec(IDeliveryReader, instance=True)
    reader.list_for_post.return_value = ()
    await AuthorizeEventStream(access, identity).execute()
    get: GetPostDelivery = GetPostDelivery(access, identity, reader)

    assert (await get.execute(GetPostDeliveryRequest(post_id=_POST_ID))).deliveries == ()
    reader.list_for_post.assert_awaited_once_with(_POST_ID)


# UNIT-05
async def test_reaper_marks_uncertain_delivery_for_review_before_manual_retry(
    *,
    access: AccessService,
    identity: NonCallableMagicMock,
    clock: NonCallableMagicMock,
    now: datetime,
    transaction_manager: AbstractTransactionManager,
) -> None:
    target: PostTarget = PostTarget(
        id=_TARGET_ID,
        post_id=_POST_ID,
        channel_id=_CHANNEL_ID,
        external_meta={},
        sync_state=SyncState.PENDING,
        updated_at=now,
    )
    lease: timedelta = timedelta(minutes=5)
    target.start(now - 2 * lease)
    targets: NonCallableMagicMock = create_autospec(IPostTargetRepository, instance=True)
    targets.find_stuck.return_value = [target]
    targets.find_by_id.return_value = target
    scheduler: NonCallableMagicMock = create_autospec(DeliveryScheduler, instance=True)
    reap: ReapStuckDeliveries = ReapStuckDeliveries(targets, scheduler, clock, transaction_manager)

    result: ReapStuckDeliveriesResponse = await reap.execute(
        ReapStuckDeliveriesRequest(lease=lease)
    )

    assert result.abandoned == 1
    assert (target.sync_state, bool(target.last_error)) == (SyncState.NEEDS_REVIEW, True)

    targets.find_stuck.assert_awaited_once_with(now - lease, 100)
    scheduler.announce.assert_awaited_once_with(target)
    scheduler.enqueue.assert_not_awaited()

    channels: NonCallableMagicMock = create_autospec(IChannelRepository, instance=True)
    retry: RetryDelivery = RetryDelivery(
        access=access,
        identity_provider=identity,
        target_repository=targets,
        channel_repository=channels,
        scheduler=scheduler,
        clock=clock,
        transaction_manager=transaction_manager,
    )
    response: RetryDeliveryResponse = await retry.execute(
        RetryDeliveryRequest(target_id=_TARGET_ID)
    )

    assert response.sync_state is SyncState.PENDING
    assert target.last_error is None
    scheduler.enqueue.assert_awaited_once_with(
        target,
        channels.find_by_id.return_value,
        at=now,
    )


# UNIT-05
@pytest.mark.parametrize(
    ("state", "error"),
    [
        pytest.param(SyncState.SYNCED, DeliveryStateError, id="already-synced"),
        pytest.param(None, PostTargetNotFoundError, id="missing-target"),
    ],
)
async def test_manual_retry_rejects_an_ineligible_target_without_enqueuing(
    *,
    access: AccessService,
    identity: NonCallableMagicMock,
    clock: NonCallableMagicMock,
    now: datetime,
    transaction_manager: AbstractTransactionManager,
    state: SyncState | None,
    error: type[Exception],
) -> None:
    targets: NonCallableMagicMock = create_autospec(IPostTargetRepository, instance=True)
    targets.find_by_id.return_value = (
        None
        if state is None
        else PostTarget(
            id=_TARGET_ID,
            post_id=_POST_ID,
            channel_id=_CHANNEL_ID,
            updated_at=now,
            sync_state=state,
            external_meta={},
        )
    )
    scheduler: NonCallableMagicMock = create_autospec(DeliveryScheduler, instance=True)
    retry: RetryDelivery = RetryDelivery(
        access=access,
        identity_provider=identity,
        target_repository=targets,
        channel_repository=create_autospec(IChannelRepository, instance=True),
        scheduler=scheduler,
        clock=clock,
        transaction_manager=transaction_manager,
    )

    with pytest.raises(error):
        await retry.execute(RetryDeliveryRequest(target_id=_TARGET_ID))
    targets.update.assert_not_awaited()
    scheduler.enqueue.assert_not_awaited()
