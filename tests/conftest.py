# --- Backend pytest collection hooks -----------------------------------------
#
# Applies a test marker when the first directory under tests/ matches one.
#
# Related files
#   - .pytest.toml registers the markers that pytest accepts.
#
# Recipes
#   `just test`, `just cov`, `just test-report`, `just test-container`.

"""Test markers for the directories declared in .pytest.toml."""

import asyncio
from collections.abc import AsyncIterator
import os
from pathlib import Path
from typing import Any, Final
from urllib.parse import quote
from uuid import uuid4

from cryptography.fernet import Fernet
import httpx
import psycopg
from psycopg import sql
from pydantic import SecretStr
import pytest
from redis.asyncio import Redis
from sqlalchemy.engine import URL, make_url

from kop.infrastructure.database.migrator import AlembicMigrator
from kop.main.config import (
    ChannelsConfig,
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
    VkConfig,
)
from kop.main.config.service import Environment, ServiceConfig
from kop.main.di.providers import delivery
from kop.main.di.providers.database import database_conninfo, database_url
from tests.backend import (
    ORIGIN,
    Platforms,
    clear_sessions,
    eventually,
    live_api,
    login,
    seed_account,
)


_LAYER_MARKERS: Final[frozenset[str]] = frozenset({"unit", "integration", "e2e"})


# --- Collection --------------------------------------------------------------


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Apply the marker named by a test's top-level directory under tests."""
    tests_root: Path = Path(__file__).parent
    for item in items:
        if item.path.is_relative_to(tests_root):
            layer: str = item.path.relative_to(tests_root).parts[0]
            if layer in _LAYER_MARKERS:
                item.add_marker(layer)


# --- Disposable backend dependencies -----------------------------------------


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Config:
    names: tuple[str, str, str] = (
        "KOP_TEST_DATABASE_URL",
        "KOP_TEST_REDIS_URL",
        "KOP_TEST_RABBITMQ_URL",
    )
    if any(not os.environ.get(name) for name in names):
        pytest.skip("Requires the isolated PostgreSQL, Redis and RabbitMQ test services")
    database: URL
    redis: URL
    rabbit: URL
    database, redis, rabbit = (make_url(os.environ[name]) for name in names)
    # Use only test configuration, including when a developer has local settings.
    monkeypatch.chdir(tmp_path)
    for name in tuple(os.environ):
        if name.startswith("APP__") or name == "CONFIG_FILE":
            monkeypatch.delenv(name)
    return Config(
        service=ServiceConfig(environment=Environment.TESTING),
        database=DatabaseConfig(
            host=database.host or "127.0.0.1",
            port=database.port or 5432,
            username=database.username or "kop",
            database=database.database or "kop",
            password=SecretStr(database.password or ""),
            pool=PoolConfig(size=1, max_overflow=0, timeout=2),
        ),
        redis=RedisConfig(
            host=redis.host or "127.0.0.1",
            port=redis.port or 6379,
            db=int(redis.database or 0),
            password=SecretStr(redis.password) if redis.password else None,
        ),
        rabbitmq=RabbitMQConfig(
            host=rabbit.host or "127.0.0.1",
            port=rabbit.port or 5672,
            management_port=int(os.environ.get("KOP_TEST_RABBITMQ_MANAGEMENT_PORT", "15672")),
            username=rabbit.username or "guest",
            password=SecretStr(rabbit.password or ""),
            virtual_host=rabbit.database or "/",
            delivery_limit=2,
        ),
        password=PasswordConfig(rounds=4),
        session=SessionConfig(
            cookie_secure=False,
            csrf_secret=SecretStr("test-only-csrf-secret-with-32-bytes"),
            trusted_origins=(ORIGIN,),
        ),
        security=SecurityConfig(credentials_keys=(SecretStr(Fernet.generate_key().decode()),)),
        channels=ChannelsConfig(vk=VkConfig(requests_per_second=1000)),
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
async def empty_database(config: Config) -> AsyncIterator[Config]:
    name: str = f"test_{uuid4().hex}"
    async with await psycopg.AsyncConnection.connect(
        database_conninfo(config.database), autocommit=True
    ) as connection:
        await connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))

        try:
            yield config.model_copy(
                update={"database": config.database.model_copy(update={"database": name})}
            )
        finally:
            await connection.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture
async def database(empty_database: Config) -> Config:
    migrator: AlembicMigrator = AlembicMigrator(lambda: database_url(empty_database.database))
    await asyncio.to_thread(migrator.upgrade, "head")
    return empty_database


@pytest.fixture
async def redis_client(config: Config) -> AsyncIterator[Redis]:
    settings: RedisConfig = config.redis
    async with Redis(
        host=settings.host,
        port=settings.port,
        db=settings.db,
        password=settings.read_password(),
    ) as redis:
        yield redis


@pytest.fixture
async def api(database: Config, redis_client: Redis) -> AsyncIterator[httpx.AsyncClient]:
    try:
        async with live_api(database) as client:
            yield client
    finally:
        # Redis keys belonging to accounts are isolated by their generated IDs.
        async with await psycopg.AsyncConnection.connect(
            database_conninfo(database.database)
        ) as conn:
            rows: psycopg.AsyncCursor[tuple[Any, ...]] = await conn.execute("SELECT id FROM users")
            for (user_id,) in await rows.fetchall():
                await clear_sessions(redis_client, user_id)


@pytest.fixture
async def admin(api: httpx.AsyncClient, database: Config) -> httpx.AsyncClient:
    await login(api, await seed_account(database))
    return api


@pytest.fixture
async def broker(database: Config) -> AsyncIterator[Config]:
    rabbit: RabbitMQConfig = database.rabbitmq
    vhost: str = f"test-{uuid4().hex}"
    base_url: str = f"http://{rabbit.host}:{rabbit.management_port}/api"
    auth: tuple[str, str] = (rabbit.username, rabbit.read_password().get_secret_value())
    async with httpx.AsyncClient(base_url=base_url, auth=auth) as management:
        await eventually(lambda: _create_vhost(management, vhost))

        try:
            response: httpx.Response = await management.put(
                f"permissions/{vhost}/{quote(rabbit.username, safe='')}",
                json={"configure": ".*", "write": ".*", "read": ".*"},
            )
            response.raise_for_status()
            yield database.model_copy(
                update={"rabbitmq": rabbit.model_copy(update={"virtual_host": vhost})}
            )
        finally:
            (await management.delete(f"vhosts/{vhost}")).raise_for_status()


async def _create_vhost(management: httpx.AsyncClient, name: str) -> bool | None:
    try:
        response: httpx.Response = await management.put(f"vhosts/{name}")
    except httpx.ConnectError:
        return None
    response.raise_for_status()
    return True


@pytest.fixture
def platforms(monkeypatch: pytest.MonkeyPatch) -> Platforms:
    platforms: Platforms = Platforms()

    def client(**kwargs: Any) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(platforms.respond), **kwargs)

    monkeypatch.setattr(delivery, "AsyncClient", client)
    return platforms


@pytest.fixture
def telegram(platforms: Platforms) -> list[str]:
    return platforms.telegram_calls
