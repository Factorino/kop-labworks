# --- OPS: Installed CLI and independently running backend processes ---------

from __future__ import annotations

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial
from hashlib import sha256
import os
from pathlib import Path
import socket
import sys
from typing import TYPE_CHECKING

import httpx
import psycopg
from tests.backend import PASSWORD, eventually, live_api, login

from kop.main.di.providers.database import database_conninfo
from kop.presentation.api.security.session_cookie import SESSION_COOKIE_NAME


if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from redis.asyncio import Redis

    from kop.main.config import Config, DatabaseConfig, RabbitMQConfig, RedisConfig


# OPS-03
async def test_installed_cli_migrates_bootstraps_resets_and_revokes(
    empty_database: Config,
    redis_client: Redis,
) -> None:
    config: Config = empty_database
    env: dict[str, str] = _environment(config)

    await _cli(env, "db", "upgrade", "head")
    assert "8bf168acee0d" in await _cli(env, "db", "current")

    name: str = "operator-cli"
    await _cli(env, "users", "create-admin", "--username", name, "--password", PASSWORD)

    async with live_api(config) as client:
        assert (await login(client, name)).json()["user"]["role"] == "admin"

        original_token: str = client.cookies[SESSION_COOKIE_NAME]
        old_key: str = f"kop:auth:session:{sha256(original_token.encode()).hexdigest()}"

        async with await psycopg.AsyncConnection.connect(database_conninfo(config.database)) as db:
            await db.execute("UPDATE users SET status = 'blocked' WHERE username = %s", (name,))
        assert await redis_client.exists(old_key) == 1

        password: str = "New-Operator-Password-2026"
        await _cli(
            env,
            "users",
            "set-password",
            "--username",
            name,
            "--password",
            password,
            "--unblock",
        )

        assert await redis_client.exists(old_key) == 0
        assert (await client.get("/auth/me")).status_code == 401

        rejected: httpx.Response = await client.post(
            "/auth/login", json={"username": name, "password": PASSWORD}
        )
        assert rejected.status_code == 401

        assert (await login(client, name, password)).json()["user"]["role"] == "admin"
        assert (await client.post("/auth/logout")).status_code == 204


# OPS-04
async def test_installed_api_relay_and_workers_start_and_report_readiness(
    broker: Config,
    tmp_path: Path,
) -> None:
    env: dict[str, str] = _environment(broker)
    port: int = _free_port()
    env["APP__SERVER__PORT"] = str(port)

    commands: list[tuple[str, tuple[str, ...]]] = [
        ("relay", ("kop-relay",)),
        ("worker-telegram", ("kop-worker", "--channel", "telegram")),
        ("worker-vk", ("kop-worker", "--channel", "vk")),
    ]

    async with AsyncExitStack() as stack:
        processes: dict[str, asyncio.subprocess.Process] = {
            heartbeat: await stack.enter_async_context(_service(tmp_path, heartbeat, env, *args))
            for heartbeat, args in commands
        }
        api: asyncio.subprocess.Process = await stack.enter_async_context(
            _service(tmp_path, "api", env, "kop-api")
        )

        async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
            response: httpx.Response = await eventually(lambda: _ready(client, api))
            assert response.status_code == 200
            assert response.json() == {
                "ready": True,
                "dependencies": {"database": True, "redis": True},
            }
            assert (await client.get("/health")).json() == {"status": "ok"}

            for heartbeat, process in processes.items():
                await eventually(partial(_heartbeat, broker, heartbeat, process))

    # Serve the same application settings against a closed endpoint.
    env["APP__REDIS__HOST"] = "127.0.0.1"
    with socket.socket() as unavailable:
        unavailable.bind(("127.0.0.1", 0))
        env["APP__REDIS__PORT"] = str(unavailable.getsockname()[1])

        async with (
            _service(tmp_path, "api-without-redis", env, "kop-api") as api,
            httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client,
        ):
            response = await eventually(lambda: _ready(client, api))
            assert response.status_code == 503
            assert response.json() == {
                "ready": False,
                "dependencies": {"database": True, "redis": False},
            }
            assert (await client.get("/health")).json() == {"status": "ok"}


def _environment(config: Config) -> dict[str, str]:
    database: DatabaseConfig = config.database
    rabbit: RabbitMQConfig = config.rabbitmq
    redis: RedisConfig = config.redis
    env: dict[str, str] = {
        **os.environ,
        "APP__SERVICE__ENVIRONMENT": "testing",
        "APP__DATABASE__HOST": database.host,
        "APP__DATABASE__PORT": str(database.port),
        "APP__DATABASE__USERNAME": database.username,
        "APP__DATABASE__DATABASE": database.database,
        "APP__DATABASE__PASSWORD": database.read_password().get_secret_value(),
        "APP__REDIS__HOST": redis.host,
        "APP__REDIS__PORT": str(redis.port),
        "APP__REDIS__DB": str(redis.db),
        "APP__RABBITMQ__HOST": rabbit.host,
        "APP__RABBITMQ__PORT": str(rabbit.port),
        "APP__RABBITMQ__USERNAME": rabbit.username,
        "APP__RABBITMQ__PASSWORD": rabbit.read_password().get_secret_value(),
        "APP__RABBITMQ__VIRTUAL_HOST": rabbit.virtual_host,
        "APP__RABBITMQ__DELIVERY_LIMIT": str(rabbit.delivery_limit),
        "APP__SESSION__CSRF_SECRET": config.session.read_csrf_secret().decode(),
        "APP__SESSION__COOKIE_SECURE": "false",
        "APP__PASSWORD__ROUNDS": str(config.password.rounds),
        "APP__DELIVERY__HEARTBEAT_DIR": str(config.delivery.heartbeat_dir),
        "APP__MEDIA__ROOT": str(config.media.root),
    }
    redis_password: str | None
    if redis_password := redis.read_password():
        env["APP__REDIS__PASSWORD"] = redis_password
    return env


async def _start(env: dict[str, str], *args: str, stdout: int) -> asyncio.subprocess.Process:
    path: Path = Path(sys.executable).with_name(args[0])
    return await asyncio.create_subprocess_exec(
        path,
        *args[1:],
        env=env,
        stdout=stdout,
        stderr=asyncio.subprocess.STDOUT,
    )


async def _cli(env: dict[str, str], *args: str) -> str:
    process: asyncio.subprocess.Process = await _start(
        env, "kop-cli", *args, stdout=asyncio.subprocess.PIPE
    )
    try:
        async with asyncio.timeout(10):
            output: bytes
            output, _ = await process.communicate()
    finally:
        await _stop(process)

    assert process.returncode == 0, output.decode()
    return output.decode()


@asynccontextmanager
async def _service(
    directory: Path,
    name: str,
    env: dict[str, str],
    *args: str,
) -> AsyncIterator[asyncio.subprocess.Process]:
    log: Path = directory / f"{name}.log"
    with log.open("wb") as stream:
        process: asyncio.subprocess.Process = await _start(env, *args, stdout=stream.fileno())
        try:
            yield process
            assert process.returncode is None, await asyncio.to_thread(log.read_text)
        except TimeoutError as error:
            output: str = await asyncio.to_thread(log.read_text)
            raise AssertionError(f"{name} did not become ready: {output}") from error
        finally:
            await _stop(process)


async def _stop(process: asyncio.subprocess.Process) -> None:
    if process.returncode is None:
        process.terminate()
        try:
            async with asyncio.timeout(5):
                await process.wait()
        except TimeoutError:
            process.kill()
            await process.wait()


async def _ready(
    client: httpx.AsyncClient,
    process: asyncio.subprocess.Process,
) -> httpx.Response | None:
    assert process.returncode is None
    try:
        return await client.get("/ready")
    except httpx.ConnectError:
        return None


async def _heartbeat(
    config: Config,
    name: str,
    process: asyncio.subprocess.Process,
) -> bool | None:
    assert process.returncode is None
    return True if (config.delivery.heartbeat_dir / name).is_file() else None


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])
