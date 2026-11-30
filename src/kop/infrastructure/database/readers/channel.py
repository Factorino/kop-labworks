from collections.abc import Callable
from typing import Final, override

from adaptix import P
from adaptix.conversion import get_converter, link
from sqlalchemy import Result, Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.dto.views.channel import ChannelView
from kop.application.interfaces.readers.channel import IChannelReader
from kop.domain.identifiers import ChannelId
from kop.infrastructure.database.common.errors.handler import handle_sqlalchemy_errors
from kop.infrastructure.database.models.channel import ChannelORM


_to_view: Final[Callable[[ChannelORM], ChannelView]] = get_converter(
    ChannelORM,
    ChannelView,
    recipe=[link(P[ChannelORM].destination, P[ChannelView].destination, coercer=str)],
)


class SAChannelReader(IChannelReader):
    def __init__(self, session: AsyncSession) -> None:
        self._session: AsyncSession = session

    @override
    @handle_sqlalchemy_errors
    async def find_by_id(self, channel_id: ChannelId) -> ChannelView | None:
        row: ChannelORM | None = await self._session.get(ChannelORM, channel_id)
        return None if row is None else _to_view(row)

    @override
    @handle_sqlalchemy_errors
    async def list_all(self) -> tuple[ChannelView, ...]:
        query: Select[tuple[ChannelORM]] = select(ChannelORM).order_by(
            ChannelORM.type,
            ChannelORM.title,
        )
        result: Result[tuple[ChannelORM]] = await self._session.execute(query)
        return tuple(_to_view(row) for row in result.scalars())
