from collections.abc import Callable, Iterable
from datetime import datetime
from typing import TYPE_CHECKING, Final, TypedDict, override

from adaptix import P
from adaptix.conversion import get_converter, link
from sqlalchemy import Result, Select, delete, select, update

from kop.application.errors.channel import ChannelNotFoundError
from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.domain.entities.channel import Channel, ChannelDestination
from kop.domain.identifiers import ChannelId
from kop.domain.value_objects.channel_type import ChannelType
from kop.infrastructure.database.models.channel import ChannelORM
from kop.infrastructure.database.repositories.base import SARepository


if TYPE_CHECKING:
    from sqlalchemy.sql.dml import Delete, Update


class _ChannelValues(TypedDict):
    type: str
    title: str
    destination: ChannelDestination
    is_active: bool
    created_at: datetime
    updated_at: datetime


_to_values: Final[Callable[[Channel], _ChannelValues]] = get_converter(
    Channel,
    _ChannelValues,
    recipe=[link(P[Channel].type, P[_ChannelValues].type, coercer=str)],
)
_to_domain: Final[Callable[[ChannelORM], Channel]] = get_converter(
    ChannelORM,
    Channel,
    recipe=[
        link(P[ChannelORM].type, P[Channel].type, coercer=lambda value: ChannelType(value=value)),
    ],
)


class SAChannelRepository(SARepository[Channel, ChannelORM], IChannelRepository):
    _model: type[ChannelORM] = ChannelORM

    @override
    async def find_by_id(self, channel_id: ChannelId) -> Channel | None:
        return await self._find(ChannelORM.id == channel_id)

    @override
    async def find_many(self, channel_ids: Iterable[ChannelId]) -> dict[ChannelId, Channel]:
        ids: list[ChannelId] = list(channel_ids)
        if not ids:
            return {}
        query: Select[tuple[ChannelORM]] = select(ChannelORM).where(ChannelORM.id.in_(ids))
        result: Result[tuple[ChannelORM]] = await self._execute(query)
        return {row.id: _to_domain(row) for row in result.scalars()}

    @override
    async def exists(self, channel_type: ChannelType, destination: ChannelDestination) -> bool:
        return await self._exists(
            ChannelORM.type == channel_type.value,
            ChannelORM.destination == destination,
        )

    @override
    async def add(self, channel: Channel) -> None:
        values: _ChannelValues = _to_values(channel)
        self._session.add(ChannelORM(id=channel.id, credentials=None, **values))

    @override
    async def update(self, channel: Channel) -> None:
        # The credentials store owns the encrypted column.
        values: _ChannelValues = _to_values(channel)
        statement: Update = (
            update(ChannelORM)
            .where(ChannelORM.id == channel.id)
            .values(**values)
            .returning(ChannelORM.id)
        )
        result: Result[tuple[ChannelId]] = await self._execute(statement)
        if result.scalar_one_or_none() is None:
            raise ChannelNotFoundError(value=channel.id)

    @override
    async def delete(self, channel: Channel) -> None:
        statement: Delete = delete(ChannelORM).where(ChannelORM.id == channel.id)
        await self._execute(statement)

    @override
    def _to_domain(self, orm_object: ChannelORM) -> Channel:
        return _to_domain(orm_object)
