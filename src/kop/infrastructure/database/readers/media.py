from collections.abc import Callable
from typing import Final, override

from adaptix import P
from adaptix.conversion import get_converter, link

from kop.application.dto.views.media import StoredMediaView
from kop.application.interfaces.readers.media import IMediaReader
from kop.domain.identifiers import MediaId
from kop.infrastructure.database.models.media_asset import MediaAssetORM
from kop.infrastructure.database.readers.base import SAReader


_to_view: Final[Callable[[MediaAssetORM], StoredMediaView]] = get_converter(
    MediaAssetORM,
    StoredMediaView,
    recipe=[
        link(
            P[MediaAssetORM].format,
            P[StoredMediaView].mime_type,
            coercer=lambda fmt: fmt.mime_type,
        ),
        link(P[MediaAssetORM].checksum, P[StoredMediaView].checksum, coercer=bytes.hex),
    ],
)


class SAMediaReader(SAReader[MediaAssetORM], IMediaReader):
    _model: type[MediaAssetORM] = MediaAssetORM

    @override
    async def find_by_id(self, media_id: MediaId) -> StoredMediaView | None:
        row: MediaAssetORM | None = await self._find_row(MediaAssetORM.id == media_id)
        return None if row is None else _to_view(row)
