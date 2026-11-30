from collections.abc import AsyncIterator

from dishka import Provider, Scope, from_context, provide
from psycopg.conninfo import make_conninfo
from redis.asyncio import Redis
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.auth.session_provider import ISessionProvider, SessionId
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.domain.identifiers import UserId
from kop.infrastructure.auth.password_hasher import BcryptPasswordHasher
from kop.infrastructure.auth.session_provider import RedisSessionProvider
from kop.infrastructure.common.clock import SystemClock
from kop.infrastructure.common.id_generator import UUIDv7Generator
from kop.infrastructure.database.common.errors.handler import translate_database_errors
from kop.infrastructure.database.common.errors.policy import POLICY
from kop.infrastructure.database.common.errors.violations import install
from kop.infrastructure.database.repositories.user import SAUserRepository
from kop.infrastructure.database.transaction_manager import SATransactionManager
from kop.main.config import Config, DatabaseConfig


class RuntimeProvider(Provider):
    config = from_context(Config, scope=Scope.APP)
    clock = provide(SystemClock, provides=IClock, scope=Scope.APP)

    user_repository = provide(SAUserRepository, provides=IUserRepository, scope=Scope.REQUEST)
    transaction_manager = provide(
        SATransactionManager, provides=AbstractTransactionManager, scope=Scope.REQUEST
    )

    @provide(scope=Scope.APP)
    def user_ids(self) -> IIdGenerator[UserId]:
        return UUIDv7Generator[UserId]()

    @provide(scope=Scope.APP)
    def password_hasher(self, config: Config) -> IPasswordHasher:
        pepper = config.password.read_pepper()
        return BcryptPasswordHasher(pepper=pepper, rounds=config.password.rounds)

    @provide(scope=Scope.APP)
    async def engine(self, config: Config) -> AsyncIterator[AsyncEngine]:
        engine = create_async_engine(
            database_url(config.database), pool_pre_ping=True, hide_parameters=True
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

    @provide(scope=Scope.APP)
    async def redis(self, config: Config) -> AsyncIterator[Redis]:
        password = config.redis.read_password()
        async with Redis(
            host=config.redis.host,
            port=config.redis.port,
            db=config.redis.db,
            password=password,
            socket_connect_timeout=5,
            socket_timeout=5,
        ) as client:
            yield client

    @provide(scope=Scope.APP)
    def sessions(self, redis: Redis, clock: IClock, config: Config) -> ISessionProvider:
        return RedisSessionProvider(
            redis,
            clock,
            UUIDv7Generator[SessionId](),
            idle_ttl=config.session.idle_ttl,
            absolute_ttl=config.session.absolute_ttl,
            touch_interval=config.session.touch_interval,
        )


def database_url(config: DatabaseConfig) -> URL:
    password = config.read_password()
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
    url = database_url(config)
    options = url.translate_connect_args(username="user", database="dbname")
    return make_conninfo(**options, connect_timeout=5)
