from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, override

from kop.application.dto.base import DTO
from kop.application.dto.views.media import MediaView, StoredMediaView
from kop.application.errors.media import MediaNotFoundError
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.media import IMediaReader
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.domain.identifiers import MediaId


class GetMediaFileRequest(DTO):
    media_id: MediaId


@dataclass(frozen=True, slots=True, kw_only=True)
class GetMediaFileResponse:
    media: MediaView
    chunks: AsyncIterator[bytes]


class GetMediaFile(Interactor[GetMediaFileRequest, GetMediaFileResponse]):
    def __init__(self, media_reader: IMediaReader, media_storage: IMediaStorage) -> None:
        self._media_reader: IMediaReader = media_reader
        self._storage: IMediaStorage = media_storage

    @override
    async def execute(self, request: GetMediaFileRequest) -> GetMediaFileResponse:
        stored: StoredMediaView | None = await self._media_reader.find_by_id(request.media_id)
        if stored is None:
            raise MediaNotFoundError(value=request.media_id)

        metadata: dict[str, Any] = stored.model_dump(exclude={"storage_key"})
        media: MediaView = MediaView.model_validate(metadata)
        chunks: AsyncIterator[bytes] = await self._storage.open(stored.storage_key)
        return GetMediaFileResponse(media=media, chunks=chunks)
