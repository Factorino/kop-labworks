from collections.abc import Mapping
from enum import StrEnum, auto
from types import MappingProxyType
from typing import Final


class ImageFormat(StrEnum):
    JPEG = auto()
    PNG = auto()
    WEBP = auto()
    GIF = auto()

    @property
    def mime_type(self) -> str:
        return _MIME_TYPES[self]

    @property
    def extension(self) -> str:
        return _EXTENSIONS[self]


_MIME_TYPES: Final[Mapping[ImageFormat, str]] = MappingProxyType(
    {
        ImageFormat.JPEG: "image/jpeg",
        ImageFormat.PNG: "image/png",
        ImageFormat.WEBP: "image/webp",
        ImageFormat.GIF: "image/gif",
    },
)

_EXTENSIONS: Final[Mapping[ImageFormat, str]] = MappingProxyType(
    {
        ImageFormat.JPEG: "jpg",
        ImageFormat.PNG: "png",
        ImageFormat.WEBP: "webp",
        ImageFormat.GIF: "gif",
    },
)
