from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any

from dishka import BaseScope, Provider, Scope, provide
from dishka.dependency_source import CompositeDependencySource
from psycopg.conninfo import make_conninfo
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.infrastructure.database.common.errors.handler import translate_database_errors
from kop.infrastructure.database.common.errors.policy import POLICY
from kop.infrastructure.database.common.errors.violations import install
from kop.infrastructure.database.transaction_manager import SATransactionManager
from kop.main.config.database import DatabaseConfig


if TYPE_CHECKING:
    from pydantic import SecretStr

    from kop.main.config.database import PoolConfig


class DatabaseProvider(Provider):
    scope: BaseScope | None = Scope.APP

    transaction_manager: CompositeDependencySource = provide(
        SATransactionManager, provides=AbstractTransactionManager, scope=Scope.REQUEST
    )

    @provide
    async def engine(self, config: DatabaseConfig) -> AsyncIterator[AsyncEngine]:
        pool: PoolConfig = config.pool
        engine: AsyncEngine = create_async_engine(
            database_url(config),
            pool_size=pool.size,
            max_overflow=pool.max_overflow,
            pool_timeout=pool.timeout,
            pool_recycle=pool.recycle,
            pool_pre_ping=pool.pre_ping,
            echo=config.echo,
            hide_parameters=True,
        )
        try:
            install(engine, POLICY)
            yield engine
        finally:
            await engine.dispose()

    @provide(scope=Scope.REQUEST)
    async def session(self, engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
        with translate_database_errors():
            async with AsyncSession(engine, expire_on_commit=False) as session:
                yield session


def database_url(config: DatabaseConfig) -> URL:
    password: SecretStr = config.read_password()
    return URL.create(
        "postgresql+psycopg",
        username=config.username,
        password=password.get_secret_value(),
        host=config.host,
        port=config.port,
        database=config.database,
        query={"connect_timeout": "5"},
    )


def database_conninfo(config: DatabaseConfig) -> str:
    url: URL = database_url(config)
    options: dict[str, Any] = url.translate_connect_args(username="user", database="dbname")
    return make_conninfo(**options, connect_timeout=5)
