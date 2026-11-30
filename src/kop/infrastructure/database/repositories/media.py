from collections.abc import Callable
from typing import Final, override

from adaptix.conversion import get_converter
from sqlalchemy import Result, Select, select

from kop.application.interfaces.repositories.media import IMediaRepository
from kop.domain.entities.media_asset import MediaAsset
from kop.domain.identifiers import MediaId
from kop.infrastructure.database.models.media_asset import MediaAssetORM
from kop.infrastructure.database.repositories.base import SARepository


_to_orm: Final[Callable[[MediaAsset], MediaAssetORM]] = get_converter(MediaAsset, MediaAssetORM)
_to_domain: Final[Callable[[MediaAssetORM], MediaAsset]] = get_converter(MediaAssetORM, MediaAsset)


class SAMediaRepository(SARepository[MediaAsset, MediaAssetORM], IMediaRepository):
    _model: type[MediaAssetORM] = MediaAssetORM

    @override
    async def add(self, asset: MediaAsset) -> None:
        self._session.add(_to_orm(asset))

    @override
    async def find_missing(self, media_ids: frozenset[MediaId]) -> frozenset[MediaId]:
        if not media_ids:
            return frozenset()
        query: Select[tuple[MediaId]] = select(MediaAssetORM.id).where(
            MediaAssetORM.id.in_(media_ids)
        )
        result: Result[tuple[MediaId]] = await self._execute(query)
        found: frozenset[MediaId] = frozenset(result.scalars().all())
        return media_ids - found

    @override
    async def find_many(self, media_ids: frozenset[MediaId]) -> dict[MediaId, MediaAsset]:
        if not media_ids:
            return {}
        query: Select[tuple[MediaAssetORM]] = select(MediaAssetORM).where(
            MediaAssetORM.id.in_(media_ids),
        )
        result: Result[tuple[MediaAssetORM]] = await self._execute(query)
        return {row.id: _to_domain(row) for row in result.scalars()}

    @override
    def _to_domain(self, orm_object: MediaAssetORM) -> MediaAsset:
        return _to_domain(orm_object)
