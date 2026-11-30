from collections.abc import Sequence

from dishka import BaseScope, Provider, Scope, provide
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio.engine import AsyncEngine

from kop.application.interfaces.system.dependency_probe import IDependencyProbe
from kop.application.queries.system.check_readiness import CheckReadiness
from kop.infrastructure.auth.redis_probe import RedisProbe
from kop.infrastructure.database.probe import SADatabaseProbe
from kop.main.config import Config


class SystemProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def probes(
        self, engine: AsyncEngine, redis: Redis, config: Config
    ) -> Sequence[IDependencyProbe]:
        timeout = config.api.readiness_timeout_seconds
        return (
            SADatabaseProbe(engine, timeout_seconds=timeout),
            RedisProbe(redis, timeout_seconds=timeout),
        )

    @provide
    def check_readiness(self, probes: Sequence[IDependencyProbe]) -> CheckReadiness:
        return CheckReadiness(probes)
