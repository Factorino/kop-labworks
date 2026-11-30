from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

from aio_pika.abc import AbstractRobustConnection
from aio_pika.connection import make_url
from dishka import BaseScope, Provider, Scope, provide

from kop.application.interfaces.messaging.task_broker import ITaskBroker
from kop.infrastructure.messaging.rabbitmq import RabbitTaskBroker, connect
from kop.main.channels import CHANNEL_TYPES
from kop.main.config.rabbitmq import RabbitMQConfig


if TYPE_CHECKING:
    from yarl import URL


class BrokerProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    async def broker_connection(
        self, config: RabbitMQConfig
    ) -> AsyncIterator[AbstractRobustConnection]:
        url: URL = make_url(
            host=config.host,
            port=config.port,
            login=config.username,
            password=config.read_password().get_secret_value(),
            virtualhost=config.virtual_host,
        )
        connection: AbstractRobustConnection = await connect(str(url))
        try:
            yield connection
        finally:
            await connection.close()

    @provide
    async def task_broker(
        self, connection: AbstractRobustConnection, config: RabbitMQConfig
    ) -> ITaskBroker:
        return await RabbitTaskBroker.open(
            connection,
            CHANNEL_TYPES,
            delivery_limit=config.delivery_limit,
        )
