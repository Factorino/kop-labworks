import asyncio
import inspect
from typing import ClassVar, override

from redis.asyncio import Redis
from redis.exceptions import RedisError
import structlog

from kop.application.interfaces.system.dependency_probe import IDependencyProbe


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)


class RedisProbe(IDependencyProbe):
    name: ClassVar[str] = "redis"

    def __init__(self, redis: Redis, timeout_seconds: float) -> None:
        self._redis: Redis = redis
        self._timeout_seconds: float = timeout_seconds

    @override
    async def is_available(self) -> bool:
        try:
            async with asyncio.timeout(self._timeout_seconds):
                reply: object = self._redis.ping()
                if inspect.isawaitable(reply):
                    await reply
        except (RedisError, OSError):
            await _logger.awarning("readiness.dependency_unavailable", dependency=self.name)
            return False
        return True
