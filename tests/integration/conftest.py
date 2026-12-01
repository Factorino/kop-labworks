"""SQLAlchemy fixtures bound to the migrated test database."""

from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

from aio_pika.abc import AbstractRobustConnection
from aio_pika.connection import make_url
import pytest
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from kop.infrastructure.database.common.errors.policy import POLICY
from kop.infrastructure.database.common.errors.violations import install
from kop.infrastructure.messaging.rabbitmq import connect
from kop.main.config import Config, RabbitMQConfig
from kop.main.di.providers.database import database_url


if TYPE_CHECKING:
    from yarl import URL


@pytest.fixture
async def sessions(database: Config) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(database_url(database.database))
    install(engine, POLICY)

    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest.fixture
async def rabbit_connection(broker: Config) -> AsyncIterator[AbstractRobustConnection]:
    settings: RabbitMQConfig = broker.rabbitmq
    url: URL = make_url(
        host=settings.host,
        port=settings.port,
        login=settings.username,
        password=settings.read_password().get_secret_value(),
        virtualhost=settings.virtual_host,
    )
    connection: AbstractRobustConnection = await connect(str(url))
    async with connection:
        yield connection
