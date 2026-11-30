import asyncio
from collections.abc import Mapping
from io import BytesIO
from types import MappingProxyType
from typing import Final, override

from PIL import Image, UnidentifiedImageError

from kop.application.errors.media import UnsupportedMediaError
from kop.application.interfaces.media.image_inspector import IImageInspector, ImageInfo
from kop.domain.enums.image_format import ImageFormat


_FORMATS: Final[Mapping[str, ImageFormat]] = MappingProxyType(
    {
        "JPEG": ImageFormat.JPEG,
        "PNG": ImageFormat.PNG,
        "WEBP": ImageFormat.WEBP,
        "GIF": ImageFormat.GIF,
    },
)

_INVALID_REASON: Final[str] = "not a valid JPEG, PNG, WebP or GIF image"

_DECODE_ERRORS: Final[tuple[type[BaseException], ...]] = (
    UnidentifiedImageError,
    Image.DecompressionBombError,
    OSError,
    SyntaxError,
    ValueError,
)


class PillowImageInspector(IImageInspector):
    def __init__(self, max_pixels: int) -> None:
        self._max_pixels: int = max_pixels

    @override
    async def inspect(self, data: bytes) -> ImageInfo:
        return await asyncio.to_thread(self._inspect, data)

    def _inspect(self, data: bytes) -> ImageInfo:
        info: ImageInfo = self._read_header(data)

        if info.width * info.height > self._max_pixels:
            raise UnsupportedMediaError(reason=f"the image exceeds {self._max_pixels} pixels")

        self._verify(data)
        return info

    @staticmethod
    def _read_header(data: bytes) -> ImageInfo:
        try:
            with Image.open(BytesIO(data), formats=list(_FORMATS)) as image:
                name: str | None = image.format
                width, height = image.size
        except _DECODE_ERRORS as error:
            raise UnsupportedMediaError(reason=_INVALID_REASON) from error

        image_format: ImageFormat | None = _FORMATS.get(name) if name is not None else None
        if image_format is None:
            raise UnsupportedMediaError(reason=_INVALID_REASON)
        return ImageInfo(format=image_format, width=width, height=height)

    @staticmethod
    def _verify(data: bytes) -> None:
        try:
            with Image.open(BytesIO(data), formats=list(_FORMATS)) as image:
                image.verify()
        except _DECODE_ERRORS as error:
            raise UnsupportedMediaError(reason=_INVALID_REASON) from error
