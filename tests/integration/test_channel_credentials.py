# --- PG: Channel credential encryption and key rotation ---------------------

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from cryptography.fernet import Fernet, InvalidToken
import orjson
from pydantic import SecretStr
import pytest
from sqlalchemy import Result, select
from tests.integration.data import make_channel

from kop.application.interfaces.channels.credentials import IChannelCredentialsStore
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.domain.entities.channel import Channel, ChannelDestination
from kop.infrastructure.database.models.channel import ChannelORM
from kop.infrastructure.database.repositories.channel import SAChannelRepository
from kop.main.api.container import create_container
from kop.main.config import SecurityConfig


if TYPE_CHECKING:
    from dishka import AsyncContainer
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from kop.domain.identifiers import ChannelId
    from kop.main.config import Config


# PG-08
async def test_credentials_use_current_key_and_remain_readable_after_rotation(
    database: Config,
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    old_channel: Channel = make_channel()
    new_channel: Channel = replace(make_channel(), destination=ChannelDestination("@another"))
    old_secret: dict[str, str] = {"bot_token": "fixture-old"}
    new_secret: dict[str, str] = {"bot_token": "fixture-new"}
    old_key: str = database.security.read_credentials_keys()[0]
    current_key: bytes = Fernet.generate_key()
    rotated: Config = database.model_copy(
        update={
            "security": SecurityConfig(
                credentials_keys=(SecretStr(current_key.decode()), SecretStr(old_key)),
            )
        }
    )
    async with sessions() as session:
        await SAChannelRepository(session).add(old_channel)
        await SAChannelRepository(session).add(new_channel)
        await session.commit()

    await _write_and_read(database, old_channel.id, old_secret)
    await _write_and_read(rotated, new_channel.id, new_secret)
    container: AsyncContainer = create_container(rotated)
    try:
        async with container() as request:
            store: IChannelCredentialsStore = await request.get(IChannelCredentialsStore)
            assert await store.load(old_channel.id) == old_secret
    finally:
        await container.close()

    async with sessions() as session:
        rows: Result[tuple[ChannelId, bytes | None]] = await session.execute(
            select(ChannelORM.id, ChannelORM.credentials)
        )
        tokens: dict[ChannelId, bytes | None] = dict(rows.tuples().all())
    old_token: bytes | None
    new_token: bytes | None
    old_token, new_token = tokens[old_channel.id], tokens[new_channel.id]

    assert old_token is not None
    assert new_token is not None
    assert b"fixture-old" not in old_token
    assert b"fixture-new" not in new_token
    assert orjson.loads(Fernet(old_key).decrypt(old_token)) == old_secret
    assert orjson.loads(Fernet(current_key).decrypt(new_token)) == new_secret

    with pytest.raises(InvalidToken):
        Fernet(old_key).decrypt(new_token)


async def _write_and_read(config: Config, channel_id: ChannelId, data: dict[str, str]) -> None:
    container: AsyncContainer = create_container(config)
    try:
        async with container() as request:
            store: IChannelCredentialsStore = await request.get(IChannelCredentialsStore)
            await store.save(channel_id, data)
            await (await request.get(AbstractTransactionManager)).commit()

        async with container() as request:
            assert await (await request.get(IChannelCredentialsStore)).load(channel_id) == data
    finally:
        await container.close()
