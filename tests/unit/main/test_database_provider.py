# --- UNIT: Database provider and pool configuration -------------------------

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import Mock

from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from kop.main.config import Config, DatabaseConfig, PoolConfig
from kop.main.di.container import create_container
from kop.main.di.providers import database


if TYPE_CHECKING:
    from dishka import AsyncContainer
    import pytest


# UNIT-115
async def test_container_shares_engine_with_configured_pool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    factory: Mock = Mock(wraps=create_async_engine)
    monkeypatch.setattr(database, "create_async_engine", factory)
    settings: DatabaseConfig = DatabaseConfig(
        password=SecretStr("tests-only"),
        pool=PoolConfig(size=2, max_overflow=0, timeout=4, recycle=-1, pre_ping=False),
        echo=True,
    )
    container: AsyncContainer = create_container(Config(database=settings))
    try:
        engine: AsyncEngine = await container.get(AsyncEngine)
        async with container() as request:
            session: AsyncSession = await request.get(AsyncSession)
            assert session.bind is engine

        async with container() as another_request:
            other_session: AsyncSession = await another_request.get(AsyncSession)
            assert other_session is not session
            assert other_session.bind is engine
    finally:
        await container.close()

    factory.assert_called_once_with(
        database.database_url(settings),
        pool_size=2,
        max_overflow=0,
        pool_timeout=4,
        pool_recycle=-1,
        pool_pre_ping=False,
        echo=True,
        hide_parameters=True,
    )
