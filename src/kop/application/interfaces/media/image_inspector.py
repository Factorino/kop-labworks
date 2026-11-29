from abc import abstractmethod
from typing import Protocol

from kop.application.dto.base import DTO
from kop.domain.enums.image_format import ImageFormat


class ImageInfo(DTO):
    """Detected image format and dimensions."""

    format: ImageFormat
    width: int
    height: int


class IImageInspector(Protocol):
    """Identify and validate uploaded images."""

    @abstractmethod
    async def inspect(self, data: bytes) -> ImageInfo:
        """Determine the image format and dimensions from its bytes."""
