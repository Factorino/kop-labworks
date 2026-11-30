from collections.abc import AsyncIterator

from dishka import BaseScope, Provider, Scope, provide
from redis.asyncio import Redis

from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.auth.session_provider import ISessionProvider, SessionId
from kop.application.interfaces.common.clock import IClock
from kop.infrastructure.auth.password_hasher import BcryptPasswordHasher
from kop.infrastructure.auth.session_provider import RedisSessionProvider
from kop.infrastructure.common.id_generator import UUIDv7Generator
from kop.main.config.auth import PasswordConfig, SessionConfig
from kop.main.config.redis import RedisConfig


class AuthProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def password_hasher(self, config: PasswordConfig) -> IPasswordHasher:
        pepper: bytes = config.read_pepper()
        return BcryptPasswordHasher(pepper=pepper, rounds=config.rounds)

    @provide
    async def redis(self, config: RedisConfig) -> AsyncIterator[Redis]:
        password: str | None = config.read_password()
        async with Redis(
            host=config.host,
            port=config.port,
            db=config.db,
            password=password,
            socket_connect_timeout=5,
            socket_timeout=5,
        ) as client:
            yield client

    @provide
    def sessions(self, redis: Redis, clock: IClock, config: SessionConfig) -> ISessionProvider:
        return RedisSessionProvider(
            redis,
            clock,
            UUIDv7Generator[SessionId](),
            idle_ttl=config.idle_ttl,
            absolute_ttl=config.absolute_ttl,
            touch_interval=config.touch_interval,
        )
