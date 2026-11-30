from collections.abc import AsyncIterator
from datetime import timedelta
import random

from aio_pika.abc import AbstractRobustConnection
from aio_pika.connection import make_url
from cryptography.fernet import Fernet, MultiFernet
from dishka import BaseScope, Provider, Scope, provide, provide_all
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.commands.channels.create_channel import CreateChannel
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
from kop.application.interfaces.messaging.task_broker import ITaskBroker
from kop.application.interfaces.notifications.event_notifier import IEventNotifier
from kop.application.interfaces.notifications.event_stream import IAdminEventStream
from kop.application.interfaces.readers.channel import IChannelReader
from kop.application.interfaces.readers.delivery import IDeliveryReader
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
from kop.infrastructure.database.readers.channel import SAChannelReader
from kop.infrastructure.database.readers.delivery import SADeliveryReader
from kop.infrastructure.database.repositories.channel import SAChannelRepository
from kop.infrastructure.database.repositories.post_target import SAPostTargetRepository
from kop.infrastructure.messaging.rabbitmq import RabbitTaskBroker, connect
from kop.infrastructure.notifications.pg_listener import PgAdminEventHub
from kop.infrastructure.notifications.pg_notifier import PgEventNotifier
from kop.infrastructure.security.credentials_store import FernetChannelCredentialsStore
from kop.main.channels import build_channel_registry
from kop.main.config import ChannelsConfig, DeliveryConfig, RabbitMQConfig, SecurityConfig


class DeliveryAdaptersProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def credentials_cipher(self, config: SecurityConfig) -> MultiFernet:
        return MultiFernet([Fernet(key) for key in config.read_credentials_keys()])

    @provide
    def retry_policy(self, config: DeliveryConfig) -> RetryPolicy:
        return RetryPolicy(
            max_attempts=config.max_attempts,
            base_delay=timedelta(seconds=config.base_delay_seconds),
            max_delay=timedelta(seconds=config.max_delay_seconds),
        )

    @provide
    def channel_id_generator(self) -> IIdGenerator[ChannelId]:
        return UUIDv7Generator[ChannelId]()

    @provide
    def target_id_generator(self) -> IIdGenerator[PostTargetId]:
        return UUIDv7Generator[PostTargetId]()

    @provide
    def outbox_id_generator(self) -> IIdGenerator[OutboxMessageId]:
        return UUIDv7Generator[OutboxMessageId]()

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
    def channel_repository(self, session: AsyncSession) -> IChannelRepository:
        return SAChannelRepository(session)

    @provide(scope=Scope.REQUEST)
    def target_repository(self, session: AsyncSession) -> IPostTargetRepository:
        return SAPostTargetRepository(session)

    @provide(scope=Scope.REQUEST)
    def credentials_store(
        self,
        session: AsyncSession,
        cipher: MultiFernet,
    ) -> IChannelCredentialsStore:
        return FernetChannelCredentialsStore(session, cipher)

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

    scheduler = provide(DeliveryScheduler, scope=Scope.REQUEST)


class DeliveryApiProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    @provide(scope=Scope.APP)
    def event_hub(self) -> PgAdminEventHub:
        return PgAdminEventHub()

    @provide(scope=Scope.APP)
    def event_stream(self, hub: PgAdminEventHub) -> IAdminEventStream:
        return hub

    @provide
    def channel_reader(self, session: AsyncSession) -> IChannelReader:
        return SAChannelReader(session)

    @provide
    def delivery_reader(self, session: AsyncSession) -> IDeliveryReader:
        return SADeliveryReader(session)

    interactors = provide_all(
        CreateChannel,
        UpdateChannel,
        ListChannels,
        SetPostChannels,
        RetryDelivery,
        GetPostDelivery,
        AuthorizeEventStream,
    )


class RelayProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    async def broker_connection(
        self,
        config: RabbitMQConfig,
    ) -> AsyncIterator[AbstractRobustConnection]:
        connection = await open_broker(config)
        try:
            yield connection
        finally:
            await connection.close()

    @provide
    async def task_broker(
        self,
        connection: AbstractRobustConnection,
        registry: IChannelRegistry,
        config: RabbitMQConfig,
    ) -> ITaskBroker:
        return await RabbitTaskBroker.open(
            connection,
            sorted(registry.types()),
            delivery_limit=config.delivery_limit,
        )

    interactors = provide_all(DispatchOutbox, ReapStuckDeliveries, scope=Scope.REQUEST)


class WorkerProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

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


async def open_broker(config: RabbitMQConfig) -> AbstractRobustConnection:
    url = make_url(
        host=config.host,
        port=config.port,
        login=config.username,
        password=config.read_password().get_secret_value(),
        virtualhost=config.virtual_host,
    )
    return await connect(str(url))
