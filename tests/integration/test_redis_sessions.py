# --- REDIS: Session persistence, expiry, refresh, and revocation ------------

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import TYPE_CHECKING, Any, Final, cast
from unittest.mock import Mock
from uuid import uuid4

import pytest
from redis.asyncio.client import Pipeline
from tests.backend import clear_sessions, eventually

from kop.application.errors.auth import InvalidSessionError
from kop.application.interfaces.auth.session_provider import (
    IssuedSession,
    SessionClient,
    SessionId,
    SessionToken,
)
from kop.application.interfaces.common.clock import IClock
from kop.domain.identifiers import UserId
from kop.infrastructure.auth.session_provider import RedisSessionProvider
from kop.infrastructure.common.id_generator import UUIDv7Generator


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

    from redis.asyncio import Redis

    from kop.application.interfaces.auth.session_provider import Session


_NOW: Final[datetime] = datetime(2026, 12, 2, tzinfo=UTC)


@pytest.fixture
def clock() -> Mock:
    clock: Mock = Mock(spec=IClock)
    clock.now.return_value = _NOW
    return clock


@pytest.fixture
async def account_ids(redis_client: Redis) -> AsyncIterator[tuple[UserId, UserId]]:
    accounts: tuple[UserId, UserId] = (UserId(uuid4()), UserId(uuid4()))
    try:
        yield accounts
    finally:
        for user in accounts:
            await clear_sessions(redis_client, user)


# REDIS-01
async def test_session_hash_stores_digest_and_round_trips_optional_fields(
    redis_client: Redis,
    clock: Mock,
    account_ids: tuple[UserId, UserId],
) -> None:
    provider: RedisSessionProvider = _provider(redis_client, clock)
    user: UserId = account_ids[0]
    issued: IssuedSession = await provider.issue(user, SessionClient())
    key: str = _session_key(issued.token)
    raw: dict[bytes, bytes] = await cast(
        "Awaitable[dict[bytes, bytes]]", redis_client.hgetall(key)
    )

    assert set(raw) == {
        b"id",
        b"user_id",
        b"created_at",
        b"last_seen_at",
        b"expires_at",
        b"user_agent",
        b"ip_address",
    }
    assert raw[b"created_at"].endswith(b"+00:00")
    assert raw[b"user_agent"] == raw[b"ip_address"] == b""

    index: str = f"kop:auth:session-id:{issued.session.id}"
    assert await redis_client.get(index) == sha256(issued.token.encode()).hexdigest().encode()
    assert issued.token.encode() not in raw.values()
    assert await redis_client.exists(f"kop:auth:session:{issued.token}") == 0
    assert await provider.resolve(issued.token) == issued.session
    assert await provider.list_active(user) == [issued.session]


# REDIS-02, REDIS-05
async def test_idle_expiry_invalidates_token_and_prunes_stale_index(
    redis_client: Redis,
    clock: Mock,
    account_ids: tuple[UserId, UserId],
) -> None:
    provider: RedisSessionProvider = _provider(redis_client, clock, idle_seconds=1)
    user: UserId = account_ids[0]
    issued: IssuedSession = await provider.issue(user, SessionClient())
    assert await provider.resolve(issued.token) == issued.session

    async def expired() -> bool | None:
        return True if not await redis_client.exists(_session_key(issued.token)) else None

    await eventually(expired, seconds=4)
    with pytest.raises(InvalidSessionError):
        await provider.resolve(issued.token)

    assert await provider.list_active(user) == []
    assert await redis_client.exists(f"kop:auth:user-sessions:{user}") == 0


# REDIS-03
async def test_touch_extends_idle_ttl_only_up_to_absolute_expiry(
    redis_client: Redis,
    clock: Mock,
    account_ids: tuple[UserId, UserId],
) -> None:
    provider: RedisSessionProvider = _provider(redis_client, clock)
    issued: IssuedSession = await provider.issue(
        account_ids[0], SessionClient(user_agent="browser")
    )
    key: str = _session_key(issued.token)
    assert 8_000 < await redis_client.pttl(key) <= 10_000
    # Lower the real Redis TTL to model elapsed time without waiting for it.
    await redis_client.pexpire(key, 3_000)
    assert await provider.resolve(issued.token) == issued.session
    assert 0 < await redis_client.pttl(key) <= 3_000

    clock.now.return_value = _NOW + timedelta(seconds=16)
    touched: Session = await provider.resolve(issued.token)

    assert touched.last_seen_at == clock.now.return_value
    assert touched.expires_at == issued.session.expires_at
    assert await provider.resolve(issued.token) == touched
    assert 3_000 < await redis_client.pttl(key) <= 4_000
    assert 3_000 < await redis_client.pttl(f"kop:auth:session-id:{touched.id}") <= 4_000


# REDIS-04
async def test_revoking_one_and_all_sessions_is_scoped_to_account(
    redis_client: Redis,
    clock: Mock,
    account_ids: tuple[UserId, UserId],
) -> None:
    provider: RedisSessionProvider = _provider(redis_client, clock)
    owner: UserId
    other: UserId
    owner, other = account_ids
    first: IssuedSession = await provider.issue(owner, SessionClient())
    second: IssuedSession = await provider.issue(owner, SessionClient())
    unrelated: IssuedSession = await provider.issue(other, SessionClient())

    assert {session.id for session in await provider.list_active(owner)} == {
        first.session.id,
        second.session.id,
    }

    await provider.revoke(first.session.id)
    with pytest.raises(InvalidSessionError):
        await provider.resolve(first.token)
    assert await provider.resolve(second.token) == second.session

    await provider.revoke_all(owner)
    with pytest.raises(InvalidSessionError):
        await provider.resolve(second.token)
    assert await provider.list_active(owner) == []
    assert await provider.resolve(unrelated.token) == unrelated.session
    assert await provider.list_active(other) == [unrelated.session]


# REDIS-05
async def test_concurrent_revoke_between_watch_and_exec_cannot_restore_session(
    redis_client: Redis,
    clock: Mock,
    account_ids: tuple[UserId, UserId],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider: RedisSessionProvider = _provider(redis_client, clock)
    user: UserId = account_ids[0]
    issued: IssuedSession = await provider.issue(user, SessionClient())
    clock.now.return_value = _NOW + timedelta(seconds=3)
    watched: asyncio.Event = asyncio.Event()
    revoked: asyncio.Event = asyncio.Event()
    execute: Callable[..., Awaitable[list[Any]]] = Pipeline.execute

    async def coordinated_execute(pipe: Pipeline, *args: Any, **kwargs: Any) -> list[Any]:
        if asyncio.current_task() is touch:
            watched.set()
            await revoked.wait()
        return await execute(pipe, *args, **kwargs)

    monkeypatch.setattr(Pipeline, "execute", coordinated_execute)
    touch: asyncio.Task[Session] = asyncio.create_task(provider.resolve(issued.token))
    try:
        async with asyncio.timeout(4):
            await watched.wait()
            await provider.revoke(issued.session.id)
            revoked.set()
            with pytest.raises(InvalidSessionError):
                await touch
    finally:
        await _cancel(touch)

    assert await redis_client.exists(_session_key(issued.token)) == 0
    assert await provider.list_active(user) == []


async def _cancel(task: asyncio.Task[Session]) -> None:
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


def _provider(redis: Redis, clock: IClock, *, idle_seconds: int = 10) -> RedisSessionProvider:
    return RedisSessionProvider(
        redis,
        clock,
        UUIDv7Generator[SessionId](),
        idle_ttl=timedelta(seconds=idle_seconds),
        absolute_ttl=timedelta(seconds=20),
        touch_interval=timedelta(seconds=2),
    )


def _session_key(token: SessionToken) -> str:
    return f"kop:auth:session:{sha256(token.encode()).hexdigest()}"
