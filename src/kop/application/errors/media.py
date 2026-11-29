from typing import ClassVar

from kop.application.errors.base import ApplicationError
from kop.application.errors.common import NotFoundError
from kop.application.errors.status_code import StatusCode
from kop.domain.errors.base import error


@error
class MediaNotFoundError(NotFoundError):
    entity: str = "Media"


@error
class UnknownMediaReferenceError(ApplicationError):
    code: ClassVar[str] = StatusCode.UNKNOWN_MEDIA_REFERENCE_ERROR
    # Ids are in `detail`; formatted into the message they would read as a tuple.
    msg: str = "Content refers to media that does not exist"
    fmt: bool = False

    media_ids: tuple[str, ...]


@error
class MediaTooLargeError(ApplicationError):
    code: ClassVar[str] = StatusCode.MEDIA_TOO_LARGE_ERROR
    msg: str = "File exceeds the limit of {limit_bytes} bytes"

    limit_bytes: int


@error
class UnsupportedMediaError(ApplicationError):
    code: ClassVar[str] = StatusCode.UNSUPPORTED_MEDIA_ERROR
    msg: str = "Unsupported file: {reason}"

    reason: str
