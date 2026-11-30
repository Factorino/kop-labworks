from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import hashlib
from io import BytesIO
import os
from typing import TYPE_CHECKING, Any, cast
from uuid import uuid4

from cryptography.fernet import Fernet
import httpx
from PIL import Image
import psycopg
from pydantic import SecretStr
import pytest
from redis.asyncio import Redis
from sqlalchemy.engine import make_url

from kop.application.interfaces.messaging.outbox import RoutingKey
from kop.domain.enums.user_role import UserRole
from kop.domain.value_objects.password import PasswordHash, PlainPassword
from kop.infrastructure.auth.password_hasher import BcryptPasswordHasher
from kop.infrastructure.database.migrator import AlembicMigrator
from kop.infrastructure.notifications.pg_listener import PgAdminEventHub
from kop.main.api.app import create_app
from kop.main.config import (
    Config,
    DatabaseConfig,
    DeliveryConfig,
    MediaConfig,
    PasswordConfig,
    PoolConfig,
    RabbitMQConfig,
    RedisConfig,
    SecurityConfig,
    SessionConfig,
)
from kop.main.di.providers import delivery
from kop.main.di.providers.database import database_conninfo, database_url
from kop.main.relay.service import run_relay
from kop.main.worker.service import run_worker
from kop.presentation.api.routes.admin import events as events_route
from kop.presentation.api.security.csrf import CSRF_HEADER_NAME
from kop.presentation.api.security.session_cookie import SESSION_COOKIE_NAME


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from contextlib import AbstractAsyncContextManager
    from pathlib import Path

    from fastapi import FastAPI

    from kop.application.interfaces.notifications.event_notifier import AdminEvent


@pytest.fixture
def config(tmp_path: Path) -> Config:
    names: tuple[str, ...] = (
        "KOP_TEST_DATABASE_URL",
        "KOP_TEST_REDIS_URL",
        "KOP_TEST_RABBITMQ_URL",
    )
    dsn: tuple[str | None, ...] = tuple(os.environ.get(name) for name in names)
    if any(value is None for value in dsn):
        pytest.skip("Requires the isolated PostgreSQL, Redis and RabbitMQ test services")
    database, redis, rabbit = (make_url(value or "") for value in dsn)
    return Config(
        database=DatabaseConfig(
            host=database.host or "127.0.0.1",
            port=database.port or 5432,
            username=database.username or "kop",
            database=database.database or "kop",
            password=SecretStr(database.password or ""),
            pool=PoolConfig(size=1, max_overflow=0, timeout=2),
        ),
        redis=RedisConfig(host=redis.host or "127.0.0.1", port=redis.port or 6379),
        rabbitmq=RabbitMQConfig(
            host=rabbit.host or "127.0.0.1",
            port=rabbit.port or 5672,
            username=rabbit.username or "guest",
            password=SecretStr(rabbit.password or ""),
            virtual_host=rabbit.database or "/",
        ),
        password=PasswordConfig(rounds=4),
        session=SessionConfig(
            csrf_secret=SecretStr("test-only-csrf-secret-with-32-bytes"),
            trusted_origins=("https://panel.example",),
        ),
        security=SecurityConfig(credentials_keys=(SecretStr(Fernet.generate_key().decode()),)),
        media=MediaConfig(root=tmp_path / "media"),
        delivery=DeliveryConfig(
            heartbeat_dir=tmp_path / "health",
            relay_poll_seconds=0.05,
            reaper_interval_seconds=1,
            base_delay_seconds=0.05,
            max_delay_seconds=0.1,
        ),
    )


@pytest.fixture
def telegram(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    answers: dict[str, object] = {
        "getMe": {"id": 1},
        "getChat": {"type": "channel", "title": "Test channel"},
        "getChatMember": {"status": "creator"},
        "sendMessage": {"message_id": 42},
        "editMessageText": {"message_id": 42},
        "deleteMessage": True,
    }

    def respond(request: httpx.Request) -> httpx.Response:
        method: str = request.url.path.rsplit("/", 1)[-1]
        calls.append(method)
        if method == "editMessageText" and calls.count(method) == 1:
            return httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 1}})
        return httpx.Response(200, json={"ok": True, "result": answers[method]})

    def client(**kwargs: Any) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(delivery, "AsyncClient", client)
    return calls


@asynccontextmanager
async def _services(config: Config) -> AsyncIterator[httpx.AsyncClient]:
    stop: asyncio.Event = asyncio.Event()
    app: FastAPI = create_app(config)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="https://kop.example"
        ) as client,
        asyncio.TaskGroup() as group,
    ):
        group.create_task(run_relay(config, stop))
        group.create_task(run_worker(config, RoutingKey("telegram"), stop))
        try:
            yield client
        finally:
            stop.set()


async def _seed_admin(config: Config, role: int) -> tuple[str, str]:
    name: str = f"operator-{uuid4().hex}"
    password: str = "Runtime-Test-Password-2026"
    hasher: BcryptPasswordHasher = BcryptPasswordHasher(pepper=b"", rounds=4)
    password_hash: PasswordHash = await hasher.hash(PlainPassword(value=password))
    async with await psycopg.AsyncConnection.connect(
        database_conninfo(config.database)
    ) as connection:
        await connection.execute(
            """
            INSERT INTO users (id, username, password_hash, role, status, created_at)
            VALUES (%s, %s, %s, %s, 'active', now())
            """,
            (uuid4(), name, password_hash, role),
        )
    return name, password


async def _prepare_admin(config: Config) -> tuple[str, str]:
    migrator: AlembicMigrator = AlembicMigrator(lambda: database_url(config.database))
    if await asyncio.to_thread(migrator.current) is None:
        # The fresh Compose database exercises an account created before the role migration.
        previous: str = "e47bd7d7ab0c"
        await asyncio.to_thread(migrator.upgrade, previous)
        legacy_admin: tuple[str, str] = await _seed_admin(config, role=4)
        await asyncio.to_thread(migrator.upgrade, "head")
        await asyncio.to_thread(migrator.downgrade, previous)
        await asyncio.to_thread(migrator.upgrade, "head")
        return legacy_admin
    await asyncio.to_thread(migrator.upgrade, "head")
    return await _seed_admin(config, role=UserRole.ADMIN.value)


def _body(text: str) -> dict[str, Any]:
    return {"blocks": [{"type": "paragraph", "spans": [{"text": text}]}]}


async def _wait_for_delivery(
    client: httpx.AsyncClient, post_id: str, *, published: bool, revision: int | None
) -> None:
    async with asyncio.timeout(10):
        while True:
            response: httpx.Response = await client.get(f"/admin/posts/{post_id}/delivery")
            deliveries: list[dict[str, Any]] = response.raise_for_status().json()["deliveries"]
            if deliveries:
                target: dict[str, Any] = deliveries[0]
                if (
                    target["sync_state"] == "synced"
                    and target["is_published"] == published
                    and target["published_revision"] == revision
                ):
                    return
            await asyncio.sleep(0.05)


async def _verify_account_contract(client: httpx.AsyncClient, operator_name: str) -> None:
    name: str = f"editor-{uuid4().hex}"
    response: httpx.Response = await client.post(
        "/admin/users", json={"username": name, "password": "Another-Test-Password-2026"}
    )
    account: dict[str, Any] = response.raise_for_status().json()["user"]
    user_id: str = account["id"]
    assert account["role"] == "moderator"

    response = await client.post(
        "/admin/users/search",
        json={
            "filter": {
                "params": [
                    {"field": "role", "operator": "eq", "value": "moderator"},
                    {"field": "username", "operator": "eq", "value": name},
                ]
            }
        },
    )
    assert [user["id"] for user in response.raise_for_status().json()["page"]["data"]] == [user_id]
    response = await client.post(
        "/admin/users/search",
        json={
            "filter": {
                "params": [
                    {"field": "role", "operator": "in", "value": ["moderator", "admin"]},
                    {"field": "username", "operator": "in", "value": [name, operator_name]},
                ]
            },
            "sort": {"params": [{"field": "role", "direction": "asc"}]},
            "pagination": {"page": 2, "page_size": 1},
        },
    )
    page: dict[str, Any] = response.raise_for_status().json()["page"]
    assert page["meta"]["total"] == 2
    assert [user["username"] for user in page["data"]] == [operator_name]

    response = await client.patch(f"/admin/users/{user_id}", json={"role": "admin"})
    assert response.raise_for_status().json()["user"]["role"] == "admin"
    response = await client.delete(f"/admin/users/{user_id}")
    assert response.status_code == 204

    response = await client.delete("/auth/me")
    assert response.status_code == 409
    payload: dict[str, Any] = response.json()
    assert payload["code"] == "conflict_error"
    assert payload["detail"] == {
        "entity": "User",
        "reason": "is still referenced by other records",
    }
    current: dict[str, Any] = (await client.get("/auth/me")).raise_for_status().json()
    assert current["user"]["username"] == operator_name


async def _verify_session_hash(client: httpx.AsyncClient, config: Config) -> None:
    token: str | None = client.cookies.get(SESSION_COOKIE_NAME)
    assert token is not None
    digest: str = hashlib.sha256(token.encode()).hexdigest()
    key: str = f"kop:auth:session:{digest}"
    async with Redis(host=config.redis.host, port=config.redis.port, db=config.redis.db) as redis:
        raw: dict[bytes, bytes] = await cast("Awaitable[dict[bytes, bytes]]", redis.hgetall(key))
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
        await cast("Awaitable[int]", redis.hset(key, mapping={"user_agent": "", "ip_address": ""}))

    response: httpx.Response = await client.get("/auth/sessions")
    session: dict[str, Any] = response.raise_for_status().json()["sessions"][0]
    assert session["id"] == raw[b"id"].decode()
    assert session["is_current"] is True
    assert session["user_agent"] is None
    assert session["ip_address"] is None


async def _verify_media_contract(client: httpx.AsyncClient) -> None:
    image: BytesIO = BytesIO()
    Image.new("RGB", (3, 2), color="green").save(image, format="PNG")
    payload: bytes = image.getvalue()
    response: httpx.Response = await client.post(
        "/admin/media", files={"file": ("image.png", payload, "image/png")}
    )
    uploaded: dict[str, Any] = response.raise_for_status().json()["media"]
    assert "storage_key" not in uploaded
    response = await client.get(f"/public/media/{uploaded['id']}")
    assert response.raise_for_status().content == payload
    assert response.headers["content-type"] == "image/png"
    assert response.headers["etag"] == f'"{uploaded["checksum"]}"'


async def _configure_channel(client: httpx.AsyncClient) -> str:
    channel: httpx.Response = await client.post(
        "/admin/channels",
        json={
            "type": "telegram",
            "destination": f"@test-{uuid4().hex[:8]}",
            "credentials": {"bot_token": "fixture"},
        },
    )
    channel_id: str = channel.raise_for_status().json()["channel"]["id"]
    updated: httpx.Response = await client.patch(
        f"/admin/channels/{channel_id}", json={"title": "New title"}
    )
    assert updated.raise_for_status().json()["channel"]["title"] == "New title"
    return str(channel_id)


async def _create_post_while_streaming(
    client: httpx.AsyncClient, title: str, monkeypatch: pytest.MonkeyPatch
) -> dict[str, Any]:
    subscribed: asyncio.Event = asyncio.Event()
    subscribe: Callable[
        [PgAdminEventHub], AbstractAsyncContextManager[AsyncIterator[AdminEvent]]
    ] = PgAdminEventHub.subscribe

    @asynccontextmanager
    async def observe(hub: PgAdminEventHub) -> AsyncIterator[AsyncIterator[AdminEvent]]:
        async with subscribe(hub) as events:
            subscribed.set()
            yield events

    monkeypatch.setattr(PgAdminEventHub, "subscribe", observe)
    monkeypatch.setattr(events_route, "_MAX_STREAM_SECONDS", 0.5)
    async with asyncio.timeout(5), asyncio.TaskGroup() as group:
        stream: asyncio.Task[httpx.Response] = group.create_task(client.get("/admin/events"))
        await subscribed.wait()
        response: httpx.Response = await client.post(
            "/admin/posts", json={"title": title, "content": _body("Original")}
        )
        post: dict[str, Any] = response.raise_for_status().json()

    event_stream: httpx.Response = stream.result().raise_for_status()
    assert event_stream.headers["content-type"].startswith("text/event-stream")
    assert "event: post.changed" in event_stream.text
    assert post["post_id"] in event_stream.text
    return post


async def test_runtime_http_relay_and_worker(
    config: Config, telegram: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    name, password = await _prepare_admin(config)

    async with _services(config) as client:
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/ready")).raise_for_status().json()["ready"] is True
        anonymous: httpx.Response = await client.get("/admin/events")
        assert anonymous.status_code == 401
        assert anonymous.headers["www-authenticate"] == (
            f'Cookie realm="kop", cookie-name="{SESSION_COOKIE_NAME}"'
        )
        trace: httpx.Response = await client.get(
            "/public/posts", headers={"X-Trace-Id": "runtime-test"}
        )
        assert trace.headers["X-Trace-Id"] == "runtime-test"
        assert trace.status_code == 200

        login: dict[str, str] = {"username": name, "password": password}
        rejected: httpx.Response = await client.post(
            "/auth/login", json=login, headers={"Origin": "https://foreign.example"}
        )
        assert rejected.status_code == 403
        auth: httpx.Response = await client.post(
            "/auth/login", json=login, headers={"Origin": "https://panel.example"}
        )
        assert auth.raise_for_status().json()["user"]["role"] == "admin"
        assert SESSION_COOKIE_NAME in client.cookies
        assert "HttpOnly" in auth.headers["set-cookie"]
        assert (await client.post("/auth/logout")).status_code == 403
        client.headers[CSRF_HEADER_NAME] = auth.json()["csrf_token"]
        assert (await client.get("/auth/me")).raise_for_status().json()["user"]["username"] == name
        await _verify_session_hash(client, config)

        await _verify_media_contract(client)

        channel_id: str = await _configure_channel(client)
        title: str = f"Привет {uuid4().hex[:8]}"
        post: dict[str, Any] = await _create_post_while_streaming(client, title, monkeypatch)
        post_id: str = post["post_id"]
        slug: str = post["slug"]
        assert slug.startswith("privet-")
        assert (await client.get(f"/public/posts/{slug}")).status_code == 404
        draft: httpx.Response = await client.get(f"/admin/posts/{post_id}")
        assert draft.raise_for_status().json()["post"]["status"] == "draft"

        await _verify_account_contract(client, name)

        result: httpx.Response = await client.put(
            f"/admin/posts/{post_id}/channels", json={"channel_ids": [channel_id]}
        )
        assert result.raise_for_status().json()["channel_ids"] == [channel_id]
        online: httpx.Response = await client.post(f"/admin/posts/{post_id}/publish")
        await _wait_for_delivery(
            client, post_id, published=True, revision=online.raise_for_status().json()["revision"]
        )
        assert (await client.get(f"/public/posts/{slug}")).raise_for_status().json()["post"][
            "title"
        ] == title

        changed: httpx.Response = await client.patch(
            f"/admin/posts/{post_id}",
            json={"revision": online.json()["revision"], "content": _body("Edited")},
        )
        new_revision: int = changed.raise_for_status().json()["revision"]
        await _wait_for_delivery(client, post_id, published=True, revision=new_revision)
        stale: httpx.Response = await client.patch(
            f"/admin/posts/{post_id}", json={"revision": 1, "title": "Stale"}
        )
        assert stale.status_code == 409

        (await client.post(f"/admin/posts/{post_id}/unpublish")).raise_for_status()
        await _wait_for_delivery(client, post_id, published=False, revision=None)
        assert (await client.get(f"/public/posts/{slug}")).status_code == 404
        assert telegram == [
            "getMe",
            "getChat",
            "getChatMember",
            "sendMessage",
            "editMessageText",
            "editMessageText",
            "deleteMessage",
        ]

        bye: httpx.Response = await client.post("/auth/logout")
        assert bye.status_code == 204
        assert (await client.get("/auth/me")).status_code == 401
