# --- PG: PostgreSQL migrations from an empty database or a legacy schema ----

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any, Final
from uuid import uuid4

import psycopg
from psycopg.errors import ForeignKeyViolation
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from tests.backend import live_api, login, seed_account
from tests.integration.data import NOW, make_channel, make_post, make_user

from kop.domain.entities.post_target import PostTarget
from kop.domain.enums.user_role import UserRole
from kop.domain.identifiers import PostTargetId
from kop.infrastructure.database.migrator import AlembicMigrator
from kop.infrastructure.database.repositories.channel import SAChannelRepository
from kop.infrastructure.database.repositories.post import SAPostRepository
from kop.infrastructure.database.repositories.post_target import SAPostTargetRepository
from kop.infrastructure.database.repositories.user import SAUserRepository
from kop.main.di.providers.database import database_conninfo, database_url


if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine

    from kop.domain.entities.channel import Channel
    from kop.domain.entities.post import Post
    from kop.domain.entities.user import User
    from kop.main.config import Config


_HEAD: Final[str] = "f39b5d17c8a4"
_BEFORE_CHANNEL_CASCADE: Final[str] = "8bf168acee0d"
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


# PG-09
async def test_channel_cascade_migration_preserves_existing_targets_and_restores_restrict(
    empty_database: Config,
) -> None:
    migrator: AlembicMigrator = AlembicMigrator(lambda: database_url(empty_database.database))
    await asyncio.to_thread(migrator.upgrade, _BEFORE_CHANNEL_CASCADE)
    user: User = make_user()
    post: Post = make_post(user.id)
    channel: Channel = make_channel()
    target: PostTarget = PostTarget(
        id=PostTargetId(uuid4()),
        post_id=post.id,
        channel_id=channel.id,
        external_meta={},
        updated_at=NOW,
    )

    engine: AsyncEngine = create_async_engine(database_url(empty_database.database))
    try:
        async with AsyncSession(engine) as session:
            await SAUserRepository(session).add(user)
            await session.flush()
            await SAPostRepository(session).add(post)
            await SAChannelRepository(session).add(channel)
            await session.flush()
            await SAPostTargetRepository(session).add(target)
            await session.commit()
    finally:
        await engine.dispose()

    async with await psycopg.AsyncConnection.connect(
        database_conninfo(empty_database.database), autocommit=True
    ) as connection:
        await asyncio.to_thread(migrator.upgrade, "head")
        rows: psycopg.AsyncCursor[tuple[Any, ...]] = await connection.execute(
            "SELECT id FROM post_targets"
        )
        assert await rows.fetchall() == [(target.id,)]
        index: psycopg.AsyncCursor[tuple[Any, ...]] = await connection.execute(
            "SELECT to_regclass('public.ix_post_targets_channel_id') IS NOT NULL"
        )
        assert await index.fetchone() == (True,)

        await asyncio.to_thread(migrator.downgrade, _BEFORE_CHANNEL_CASCADE)
        index = await connection.execute(
            "SELECT to_regclass('public.ix_post_targets_channel_id') IS NOT NULL"
        )
        assert await index.fetchone() == (False,)
        with pytest.raises(ForeignKeyViolation):
            await connection.execute("DELETE FROM channels WHERE id = %s", (channel.id,))

        await asyncio.to_thread(migrator.upgrade, "head")
        await connection.execute("DELETE FROM channels WHERE id = %s", (channel.id,))
        rows = await connection.execute("SELECT id FROM post_targets")
        assert await rows.fetchall() == []
        rows = await connection.execute("SELECT id FROM posts")
        assert await rows.fetchall() == [(post.id,)]
