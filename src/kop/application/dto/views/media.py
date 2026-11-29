from datetime import datetime
from typing import Self

from kop.application.dto.base import DTO
from kop.domain.entities.media_asset import MediaAsset, StorageKey
from kop.domain.enums.image_format import ImageFormat
from kop.domain.identifiers import MediaId


class MediaView(DTO):
    id: MediaId
    format: ImageFormat
    mime_type: str
    size_bytes: int
    width: int
    height: int
    checksum: str
    original_filename: str | None
    created_at: datetime

    @classmethod
    def from_domain(cls, asset: MediaAsset) -> Self:
        return cls(
            id=asset.id,
            format=asset.format,
            mime_type=asset.format.mime_type,
            size_bytes=asset.size_bytes,
            width=asset.width,
            height=asset.height,
            checksum=asset.checksum.hex(),
            original_filename=asset.original_filename,
            created_at=asset.created_at,
        )


# Internal: the storage key never leaves the backend.
class StoredMediaView(MediaView):
    storage_key: StorageKey
