from abc import abstractmethod
from typing import Protocol

from kop.application.dto.views.media import StoredMediaView
from kop.domain.identifiers import MediaId


class IMediaReader(Protocol):
    """Read media metadata together with its internal storage key."""

    @abstractmethod
    async def find_by_id(self, media_id: MediaId) -> StoredMediaView | None:
        """Return the metadata and storage key if the media asset exists."""
