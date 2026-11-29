from dataclasses import field
from datetime import datetime
from typing import NewType

from kop.domain.entities.base import Entity, entity
from kop.domain.enums.image_format import ImageFormat
from kop.domain.identifiers import MediaId, UserId


__all__: list[str] = ["MediaAsset", "MediaId", "StorageKey"]

StorageKey = NewType("StorageKey", str)


@entity
class MediaAsset(Entity[MediaId]):
    storage_key: StorageKey
    format: ImageFormat
    size_bytes: int
    width: int
    height: int
    checksum: bytes = field(repr=False)

    original_filename: str | None = None
    uploaded_by: UserId
    created_at: datetime
