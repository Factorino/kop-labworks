from collections.abc import Mapping
from typing import override

from cryptography.fernet import InvalidToken, MultiFernet
import orjson
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.errors.channel import ChannelNotFoundError
from kop.application.errors.common import InternalError
from kop.application.interfaces.channels.credentials import IChannelCredentialsStore
from kop.domain.identifiers import ChannelId
from kop.infrastructure.database.common.errors.handler import handle_sqlalchemy_errors
from kop.infrastructure.database.models.channel import ChannelORM


class FernetChannelCredentialsStore(IChannelCredentialsStore):
    def __init__(self, session: AsyncSession, cipher: MultiFernet) -> None:
        self._session: AsyncSession = session
        self._cipher: MultiFernet = cipher

    @override
    @handle_sqlalchemy_errors
    async def save(self, channel_id: ChannelId, credentials: Mapping[str, str]) -> None:
        token: bytes = self._cipher.encrypt(orjson.dumps(dict(credentials)))
        await self._session.execute(
            update(ChannelORM).where(ChannelORM.id == channel_id).values(credentials=token),
        )

    @override
    @handle_sqlalchemy_errors
    async def load(self, channel_id: ChannelId) -> Mapping[str, str]:
        token: bytes | None = await self._session.scalar(
            select(ChannelORM.credentials).where(ChannelORM.id == channel_id),
        )
        if token is None:
            raise ChannelNotFoundError(value=channel_id)
        try:
            decoded: object = orjson.loads(self._cipher.decrypt(token))
        except (InvalidToken, orjson.JSONDecodeError) as error:
            raise InternalError from error
        if not isinstance(decoded, dict):
            raise InternalError
        return {str(key): str(value) for key, value in decoded.items()}
