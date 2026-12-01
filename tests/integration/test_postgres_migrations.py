# --- PG: PostgreSQL migrations from an empty database or a legacy schema ----

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, Final

import psycopg
from tests.backend import live_api, login, seed_account

from kop.domain.enums.user_role import UserRole
from kop.infrastructure.database.migrator import AlembicMigrator
from kop.main.di.providers.database import database_conninfo, database_url


if TYPE_CHECKING:
    from kop.main.config import Config


_HEAD: Final[str] = "8bf168acee0d"
_PREVIOUS: Final[str] = "e47bd7d7ab0c"


# PG-01
async def test_migrations_create_current_schema_from_empty_database(
    empty_database: Config,
) -> None:
    migrator: AlembicMigrator = AlembicMigrator(lambda: database_url(empty_database.database))
    assert await asyncio.to_thread(migrator.current) is None

    await asyncio.to_thread(migrator.upgrade, "head")
    assert await asyncio.to_thread(migrator.current) == _HEAD

    async with await psycopg.AsyncConnection.connect(
        database_conninfo(empty_database.database)
    ) as connection:
        rows: psycopg.AsyncCursor[tuple[Any, ...]] = await connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        )
        assert {name for (name,) in await rows.fetchall()} == {
            "alembic_version",
            "users",
            "posts",
            "media_assets",
            "channels",
            "post_targets",
            "outbox",
        }


# PG-02
async def test_legacy_roles_survive_upgrade_downgrade_and_login(empty_database: Config) -> None:
    migrator: AlembicMigrator = AlembicMigrator(lambda: database_url(empty_database.database))
    await asyncio.to_thread(migrator.upgrade, _PREVIOUS)
    admin: str = await seed_account(empty_database, role=4)
    moderator: str = await seed_account(empty_database, role=2)

    async def roles() -> dict[str, int]:
        async with await psycopg.AsyncConnection.connect(
            database_conninfo(empty_database.database)
        ) as connection:
            rows: psycopg.AsyncCursor[tuple[Any, ...]] = await connection.execute(
                "SELECT username, role FROM users"
            )
            return dict(await rows.fetchall())

    expected: dict[str, int] = {admin: UserRole.ADMIN.value, moderator: UserRole.MODERATOR.value}
    await asyncio.to_thread(migrator.upgrade, "head")
    assert await roles() == expected

    await asyncio.to_thread(migrator.downgrade, _PREVIOUS)
    assert await roles() == {admin: 4, moderator: 2}

    await asyncio.to_thread(migrator.upgrade, "head")
    assert await roles() == expected

    async with live_api(empty_database) as client:
        for name, role in [(admin, "admin"), (moderator, "moderator")]:
            assert (await login(client, name)).json()["user"]["role"] == role
            assert (await client.post("/auth/logout")).status_code == 204
