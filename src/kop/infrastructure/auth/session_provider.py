from collections.abc import Awaitable, Callable, Coroutine
from datetime import datetime, timedelta
from functools import wraps
import hashlib
import inspect
import secrets
from typing import TYPE_CHECKING, Any, Final, override
from uuid import UUID

from adaptix import LocStackPattern, P, Retort, dumper, loader
from redis.asyncio import Redis
from redis.asyncio.client import Pipeline
from redis.exceptions import RedisError, WatchError

from kop.application.errors.auth import InvalidSessionError
from kop.application.interfaces.auth.session_provider import (
    ISessionProvider,
    IssuedSession,
    Session,
    SessionClient,
    SessionId,
    SessionToken,
)
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.domain.errors.base import AppError, error
from kop.domain.identifiers import UserId


if TYPE_CHECKING:
    from redis.typing import EncodableT, FieldT


_TOKEN_BYTES: Final[int] = 32
_PREFIX: Final[str] = "kop:auth"


@error
class SessionStoreError(AppError):
    msg: str = "Cannot access the Redis session store"


def _session_key(token_digest: str) -> str:
    return f"{_PREFIX}:session:{token_digest}"


def _session_id_key(session_id: SessionId) -> str:
    return f"{_PREFIX}:session-id:{session_id}"


def _user_sessions_key(user_id: UserId) -> str:
    return f"{_PREFIX}:user-sessions:{user_id}"


def _digest(token: SessionToken) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# redis-py annotates commands as returning either a value or an awaitable.
async def _resolve[T](value: Awaitable[T] | T) -> T:
    return await value if inspect.isawaitable(value) else value


def handle_redis_errors[**P, R](
    wrapped: Callable[P, Coroutine[Any, Any, R]],
) -> Callable[P, Coroutine[Any, Any, R]]:
    @wraps(wrapped)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return await wrapped(*args, **kwargs)
        except RedisError as cause:
            raise SessionStoreError from cause

    return wrapper


class RedisSessionProvider(ISessionProvider):
    """Redis session keys under `kop:auth:`.

    Keys:
        session:{sha256(token)}   session hash
        session-id:{id}           token digest used to revoke by ID
        user-sessions:{user_id}   set of session IDs, pruned on read

    A touch refreshes the session TTL to the shorter of the idle timeout
    and the remaining absolute lifetime.
    """

    def __init__(
        self,
        redis: Redis,
        clock: IClock,
        id_generator: IIdGenerator[SessionId],
        *,
        idle_ttl: timedelta,
        absolute_ttl: timedelta,
        touch_interval: timedelta,
    ) -> None:
        self._redis: Redis = redis
        self._clock: IClock = clock
        self._id_gen: IIdGenerator[SessionId] = id_generator
        self._idle_ttl: timedelta = idle_ttl
        self._absolute_ttl: timedelta = absolute_ttl
        self._touch_interval: timedelta = touch_interval

    @override
    @handle_redis_errors
    async def issue(self, user_id: UserId, client: SessionClient) -> IssuedSession:
        token: SessionToken = SessionToken(secrets.token_urlsafe(_TOKEN_BYTES))
        now: datetime = self._clock.now()
        session: Session = Session(
            id=self._id_gen.generate(),
            user_id=user_id,
            created_at=now,
            last_seen_at=now,
            expires_at=now + self._absolute_ttl,
            user_agent=client.user_agent,
            ip_address=client.ip_address,
        )
        digest: str = _digest(token)
        ttl: timedelta = self._ttl(session, now)

        async with self._pipeline() as pipe:
            mapping: dict[FieldT, EncodableT] = _SESSION_HASH.dump(session)
            await pipe.hset(_session_key(digest), mapping=mapping)
            await pipe.expire(_session_key(digest), ttl)
            await pipe.set(_session_id_key(session.id), digest, ex=ttl)
            await pipe.sadd(_user_sessions_key(user_id), str(session.id))
            await pipe.expire(_user_sessions_key(user_id), self._absolute_ttl, gt=True)
            await pipe.expire(_user_sessions_key(user_id), self._absolute_ttl, nx=True)
            await pipe.execute()

        return IssuedSession(session=session, token=token)

    @override
    @handle_redis_errors
    async def resolve(self, token: SessionToken) -> Session:
        digest: str = _digest(token)
        session: Session | None = await self._load(digest)
        if session is None:
            raise InvalidSessionError

        now: datetime = self._clock.now()
        if now - session.last_seen_at >= self._touch_interval:
            session = session.model_copy(update={"last_seen_at": now})
            ttl: timedelta = self._ttl(session, now)
            key: str = _session_key(digest)
            async with self._pipeline() as pipe:
                await pipe.watch(key)
                if not await pipe.exists(key):
                    raise InvalidSessionError
                pipe.multi()  # type: ignore[no-untyped-call]
                await pipe.hset(key, "last_seen_at", now.isoformat())
                await pipe.expire(key, ttl)
                await pipe.expire(_session_id_key(session.id), ttl)
                try:
                    await pipe.execute()
                except WatchError:
                    current: Session | None = await self._load(digest)
                    if current is None:
                        raise InvalidSessionError from None
                    return current
        return session

    @override
    @handle_redis_errors
    async def list_active(self, user_id: UserId) -> list[Session]:
        sessions: list[Session] = []
        stale: list[str] = []
        raw_ids: set[bytes | str] = await _resolve(
            self._redis.smembers(_user_sessions_key(user_id)),
        )
        for raw_id in raw_ids:
            session_id: SessionId = SessionId(UUID(_text(raw_id)))
            digest: str | None = await self._digest_of(session_id)
            session: Session | None = None if digest is None else await self._load(digest)
            if session is None:
                stale.append(str(session_id))
            else:
                sessions.append(session)
        if stale:
            async with self._pipeline() as pipe:
                await pipe.srem(_user_sessions_key(user_id), *stale)
                await pipe.execute()
        return sorted(sessions, key=lambda item: item.last_seen_at, reverse=True)

    @override
    @handle_redis_errors
    async def revoke(self, session_id: SessionId) -> None:
        digest: str | None = await self._digest_of(session_id)
        session: Session | None = None if digest is None else await self._load(digest)
        async with self._pipeline() as pipe:
            if digest is not None:
                await pipe.delete(_session_key(digest))
            await pipe.delete(_session_id_key(session_id))
            if session is not None:
                await pipe.srem(_user_sessions_key(session.user_id), str(session_id))
            await pipe.execute()

    @override
    @handle_redis_errors
    async def revoke_all(self, user_id: UserId, *, keep: SessionId | None = None) -> None:
        raw_ids: set[bytes | str] = await _resolve(
            self._redis.smembers(_user_sessions_key(user_id)),
        )
        for raw_id in raw_ids:
            session_id: SessionId = SessionId(UUID(_text(raw_id)))
            if session_id != keep:
                await self.revoke(session_id)

    def _ttl(self, session: Session, now: datetime) -> timedelta:
        return max(
            timedelta(seconds=1),
            min(self._idle_ttl, session.expires_at - now),
        )

    async def _load(self, digest: str) -> Session | None:
        raw: dict[bytes | str, bytes | str] = await _resolve(
            self._redis.hgetall(_session_key(digest))
        )
        if not raw:
            return None
        data: dict[str, str] = {_text(key): _text(value) for key, value in raw.items()}
        return _SESSION_HASH.load(data, Session)

    async def _digest_of(self, session_id: SessionId) -> str | None:
        raw: bytes | str | None = await _resolve(self._redis.get(_session_id_key(session_id)))
        return None if raw is None else _text(raw)

    def _pipeline(self) -> Pipeline:
        return self._redis.pipeline(transaction=True)


def _load_optional_text(value: str) -> str | None:
    return value or None


def _dump_optional_text(value: str | None) -> str:
    return value or ""


def _text(value: bytes | str) -> str:
    return value.decode() if isinstance(value, bytes) else value


# Redis hashes store the optional client fields as empty strings.
_CLIENT_METADATA: Final[LocStackPattern] = P[Session].user_agent | P[Session].ip_address
_SESSION_HASH: Final[Retort] = Retort(
    recipe=[
        loader(_CLIENT_METADATA, _load_optional_text),
        dumper(_CLIENT_METADATA, _dump_optional_text),
    ],
)
