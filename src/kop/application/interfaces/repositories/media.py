from abc import abstractmethod
from typing import Protocol

from kop.domain.entities.media_asset import MediaAsset
from kop.domain.identifiers import MediaId


class IMediaRepository(Protocol):
    """Persist media metadata and resolve media references."""

    @abstractmethod
    async def add(self, asset: MediaAsset) -> None:
        """Stage metadata for a new media asset."""

    @abstractmethod
    async def find_missing(self, media_ids: frozenset[MediaId]) -> frozenset[MediaId]:
        """Return the requested identifiers that have no corresponding asset."""

    @abstractmethod
    async def find_many(self, media_ids: frozenset[MediaId]) -> dict[MediaId, MediaAsset]:
        """Return the existing assets keyed by identifier."""
