"""Shared helpers for tests using the installed backend and test services."""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from io import BytesIO
import socket
from typing import TYPE_CHECKING, Any, Final, cast
from uuid import uuid4

import httpx
from PIL import Image
import psycopg
import uvicorn

from kop.application.interfaces.messaging.outbox import RoutingKey
from kop.domain.enums.user_role import UserRole
from kop.domain.value_objects.password import PasswordHash, PlainPassword
from kop.infrastructure.auth.password_hasher import BcryptPasswordHasher
from kop.main.api.app import create_app
from kop.main.di.providers.database import database_conninfo
from kop.main.relay.service import run_relay
from kop.main.worker.service import run_worker
from kop.presentation.api.security.csrf import CSRF_HEADER_NAME


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable

    from fastapi import FastAPI
    from redis.asyncio import Redis

    from kop.domain.identifiers import UserId
    from kop.main.config import Config


PASSWORD: Final[str] = "Runtime-Test-Password-2026"
ORIGIN: Final[str] = "https://panel.example"


_TELEGRAM: Final[dict[str, object]] = {
    "getMe": {"id": 1},
    "getChat": {"type": "channel", "title": "Test channel"},
    "getChatMember": {"status": "creator"},
    "sendMessage": {"message_id": 42},
    "editMessageText": {"message_id": 42},
    "deleteMessage": True,
}
_VK: Final[dict[str, object]] = {
    "users.get": [{"id": 1}],
    "groups.getById": {
        "groups": [{"id": 123, "name": "Test group", "is_admin": 1, "admin_level": 2}]
    },
    "wall.post": {"post_id": 7},
    "wall.edit": 1,
    "wall.delete": 1,
}


class Platforms:
    def __init__(self) -> None:
        self.telegram_calls: list[str] = []
        self.requests: list[tuple[str, httpx.Request]] = []
        self.call_times: dict[str, list[datetime]] = defaultdict(list)
        self.responses: dict[str, deque[httpx.Response]] = defaultdict(deque)

    def respond(self, request: httpx.Request) -> httpx.Response:
        method: str = request.url.path.rsplit("/", 1)[-1]
        self.requests.append((method, request))
        self.call_times[method].append(datetime.now(UTC))

        host: str = request.url.host
        if host == "api.telegram.org":
            self.telegram_calls.append(method)
        elif host != "api.vk.com":
            raise AssertionError(f"Unexpected publisher host {host}")

        if self.responses[method]:
            return self.responses[method].popleft()
        if host == "api.telegram.org":
            return httpx.Response(200, json={"ok": True, "result": _TELEGRAM[method]})
        return httpx.Response(200, json={"response": _VK[method]})

    def calls(self, method: str) -> list[httpx.Request]:
        return [request for name, request in self.requests if name == method]


async def clear_sessions(redis: Redis, user_id: UserId) -> None:
    key: str = f"kop:auth:user-sessions:{user_id}"
    for session_id in await cast("Awaitable[set[bytes]]", redis.smembers(key)):
        index: str = f"kop:auth:session-id:{session_id.decode()}"
        digest: bytes | str | None = await redis.get(index)
        if isinstance(digest, bytes):
            await redis.delete(f"kop:auth:session:{digest.decode()}")
        await redis.delete(index)

    await redis.delete(key)


async def seed_account(config: Config, role: int = UserRole.ADMIN.value) -> str:
    name: str = f"operator-{uuid4().hex[:12]}"
    hasher: BcryptPasswordHasher = BcryptPasswordHasher(pepper=b"", rounds=4)
    password_hash: PasswordHash = await hasher.hash(PlainPassword(value=PASSWORD))

    async with await psycopg.AsyncConnection.connect(database_conninfo(config.database)) as conn:
        await conn.execute(
            """
            INSERT INTO users (id, username, password_hash, role, status, created_at)
            VALUES (%s, %s, %s, %s, 'active', now())
            """,
            (uuid4(), name, password_hash, role),
        )

    return name


async def login(
    client: httpx.AsyncClient, username: str, password: str = PASSWORD
) -> httpx.Response:
    response: httpx.Response = await client.post(
        "/auth/login",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )
    client.headers[CSRF_HEADER_NAME] = response.raise_for_status().json()["csrf_token"]
    return response


def body(text: str) -> dict[str, Any]:
    return {"blocks": [{"type": "paragraph", "spans": [{"text": text}]}]}


def png() -> bytes:
    image: BytesIO = BytesIO()
    Image.new("RGB", (3, 2), color="green").save(image, format="PNG")
    return image.getvalue()


async def create_post(
    client: httpx.AsyncClient,
    title: str = "Привет мир",
    content: dict[str, Any] | None = None,
) -> dict[str, Any]:
    response: httpx.Response = await client.post(
        "/admin/posts", json={"title": title, "content": content or body("Original")}
    )
    return cast("dict[str, Any]", response.raise_for_status().json())


async def create_channel(client: httpx.AsyncClient, kind: str = "telegram") -> str:
    payload: dict[str, str | dict[str, str]] = (
        {"destination": "@test-blog", "credentials": {"bot_token": "fixture"}}
        if kind == "telegram"
        else {"destination": "123", "credentials": {"access_token": "fixture"}}
    )

    response: httpx.Response = await client.post("/admin/channels", json={"type": kind, **payload})
    return str(response.raise_for_status().json()["channel"]["id"])


async def eventually[T](probe: Callable[[], Awaitable[T | None]], *, seconds: float = 10) -> T:
    async with asyncio.timeout(seconds):
        result: T | None
        while (result := await probe()) is None:  # noqa: ASYNC110 — external state has no event.
            await asyncio.sleep(0.025)
    return result


async def wait_for_delivery(
    client: httpx.AsyncClient,
    post_id: str,
    expected: dict[str, str],
    *,
    published: bool,
    revision: int | None,
) -> dict[str, dict[str, Any]]:
    url: str = f"/admin/posts/{post_id}/delivery"
    targets: dict[str, dict[str, Any]] = {}

    async def probe() -> dict[str, dict[str, Any]] | None:
        response: httpx.Response = await client.get(url)
        targets.clear()
        targets.update(
            {
                target["channel"]["id"]: target
                for target in response.raise_for_status().json()["deliveries"]
            }
        )

        if targets.keys() != expected.keys():
            return None

        for channel, state in expected.items():
            target: dict[str, Any] = targets[channel]
            if target["sync_state"] != state:
                return None
            if state == "synced" and (
                target["is_published"] != published or target["published_revision"] != revision
            ):
                return None

        return targets

    try:
        return await eventually(probe)
    except TimeoutError as error:
        raise AssertionError(f"Delivery did not reach {expected}: {targets}") from error


@asynccontextmanager
async def running_delivery(config: Config, *channels: str) -> AsyncIterator[None]:
    stop: asyncio.Event = asyncio.Event()
    async with asyncio.TaskGroup() as group:
        group.create_task(run_relay(config, stop))
        for channel in channels:
            group.create_task(run_worker(config, RoutingKey(channel), stop))

        try:
            yield
        finally:
            stop.set()


@asynccontextmanager
async def live_api(config: Config) -> AsyncIterator[httpx.AsyncClient]:
    app: FastAPI = create_app(config)
    server: uvicorn.Server = uvicorn.Server(
        uvicorn.Config(app, lifespan="on", log_config=None, access_log=False)
    )

    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port: int = listener.getsockname()[1]
        listener.listen()

        async def started() -> bool | None:
            return True if server.started else None

        async with asyncio.TaskGroup() as group:
            group.create_task(server.serve(sockets=[listener]))

            try:
                await eventually(started)
                async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
                    yield client
            finally:
                server.should_exit = True
