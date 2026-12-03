from collections.abc import AsyncIterator
from datetime import timedelta
import random

from cryptography.fernet import Fernet, MultiFernet
from dishka import BaseScope, Provider, Scope, provide, provide_all
from dishka.dependency_source import CompositeDependencySource
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.commands.channels.create_channel import CreateChannel
from kop.application.commands.channels.delete_channel import DeleteChannel
from kop.application.commands.channels.update_channel import UpdateChannel
from kop.application.commands.delivery.dispatch_outbox import DispatchOutbox
from kop.application.commands.delivery.reap_stuck_deliveries import ReapStuckDeliveries
from kop.application.commands.delivery.retry_delivery import RetryDelivery
from kop.application.commands.delivery.set_post_channels import SetPostChannels
from kop.application.commands.delivery.sync_post_target import SyncPostTarget
from kop.application.interfaces.channels.credentials import IChannelCredentialsStore
from kop.application.interfaces.channels.registry import IChannelRegistry
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.messaging.outbox import IOutbox, IOutboxRelayStore, OutboxMessageId
from kop.application.interfaces.notifications.event_notifier import IEventNotifier
from kop.application.interfaces.notifications.event_stream import IAdminEventStream
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.application.queries.channels.list_channels import ListChannels
from kop.application.queries.delivery.authorize_event_stream import AuthorizeEventStream
from kop.application.queries.delivery.get_post_delivery import GetPostDelivery
from kop.application.services.delivery import DeliveryScheduler
from kop.application.services.retry_policy import RetryPolicy
from kop.domain.identifiers import ChannelId, PostTargetId
from kop.infrastructure.common.id_generator import UUIDv7Generator
from kop.infrastructure.database.outbox import SAOutbox
from kop.infrastructure.notifications.pg_listener import PgAdminEventHub
from kop.infrastructure.notifications.pg_notifier import PgEventNotifier
from kop.infrastructure.security.credentials_store import FernetChannelCredentialsStore
from kop.main.channels import build_channel_registry
from kop.main.config.channels import ChannelsConfig
from kop.main.config.delivery import DeliveryConfig
from kop.main.config.security import SecurityConfig


class DeliveryAdaptersProvider(Provider):
    scope: BaseScope | None = Scope.APP

    scheduler: CompositeDependencySource = provide(DeliveryScheduler, scope=Scope.REQUEST)

    @provide
    def channel_id_generator(self) -> IIdGenerator[ChannelId]:
        return UUIDv7Generator[ChannelId]()

    @provide
    def target_id_generator(self) -> IIdGenerator[PostTargetId]:
        return UUIDv7Generator[PostTargetId]()

    @provide
    def outbox_id_generator(self) -> IIdGenerator[OutboxMessageId]:
        return UUIDv7Generator[OutboxMessageId]()

    @provide(scope=Scope.REQUEST)
    def outbox_adapter(
        self,
        session: AsyncSession,
        id_generator: IIdGenerator[OutboxMessageId],
    ) -> SAOutbox:
        return SAOutbox(session, id_generator)

    @provide(scope=Scope.REQUEST)
    def outbox(self, adapter: SAOutbox) -> IOutbox:
        return adapter

    @provide(scope=Scope.REQUEST)
    def outbox_relay_store(self, adapter: SAOutbox) -> IOutboxRelayStore:
        return adapter

    @provide(scope=Scope.REQUEST)
    def event_notifier(self, session: AsyncSession) -> IEventNotifier:
        return PgEventNotifier(session)


class PublishingProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def credentials_cipher(self, config: SecurityConfig) -> MultiFernet:
        return MultiFernet([Fernet(key) for key in config.read_credentials_keys()])

    @provide
    async def http_client(self, config: ChannelsConfig) -> AsyncIterator[AsyncClient]:
        async with AsyncClient(
            timeout=config.telegram.timeout_seconds,
            follow_redirects=False,
        ) as client:
            yield client

    @provide
    def channel_registry(
        self,
        http: AsyncClient,
        config: ChannelsConfig,
        media_storage: IMediaStorage,
    ) -> IChannelRegistry:
        return build_channel_registry(http, config, media_storage)

    @provide(scope=Scope.REQUEST)
    def credentials_store(
        self,
        session: AsyncSession,
        cipher: MultiFernet,
    ) -> IChannelCredentialsStore:
        return FernetChannelCredentialsStore(session, cipher)


class DeliveryApiProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    interactors: CompositeDependencySource = provide_all(
        CreateChannel,
        UpdateChannel,
        DeleteChannel,
        ListChannels,
        SetPostChannels,
        RetryDelivery,
        GetPostDelivery,
        AuthorizeEventStream,
    )

    @provide(scope=Scope.APP)
    def event_hub(self) -> PgAdminEventHub:
        return PgAdminEventHub()

    @provide(scope=Scope.APP)
    def event_stream(self, hub: PgAdminEventHub) -> IAdminEventStream:
        return hub


class RelayProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    interactors: CompositeDependencySource = provide_all(DispatchOutbox, ReapStuckDeliveries)


class WorkerProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    @provide(scope=Scope.APP)
    def retry_policy(self, config: DeliveryConfig) -> RetryPolicy:
        return RetryPolicy(
            max_attempts=config.max_attempts,
            base_delay=timedelta(seconds=config.base_delay_seconds),
            max_delay=timedelta(seconds=config.max_delay_seconds),
        )

    @provide
    def sync_post_target(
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
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
    ) -> SyncPostTarget:
        return SyncPostTarget(
            target_repository=target_repository,
            channel_repository=channel_repository,
            post_repository=post_repository,
            media_repository=media_repository,
            credentials_store=credentials_store,
            registry=registry,
            scheduler=scheduler,
            retry_policy=retry_policy,
            jitter=random.random,
            clock=clock,
            transaction_manager=transaction_manager,
        )
