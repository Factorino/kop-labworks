from collections.abc import Mapping
from traceback import format_exception
from types import MappingProxyType
from typing import Any, Final

from fastapi import Request, status
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel
import structlog

from kop.application.errors.auth import AccessDeniedError, AuthenticationError
from kop.application.errors.channel import (
    ChannelPermanentError,
    ChannelRateLimitedError,
    ChannelTransientError,
    UnsupportedChannelTypeError,
)
from kop.application.errors.common import (
    AlreadyExistsError,
    ConflictError,
    InternalError,
    NotFoundError,
    UnexpectedError,
)
from kop.application.errors.media import (
    MediaTooLargeError,
    UnknownMediaReferenceError,
    UnsupportedMediaError,
)
from kop.domain.errors.base import AppError, DomainError
from kop.domain.errors.common import ValidationError
from kop.domain.errors.delivery import DeliveryStateError
from kop.domain.errors.post import PostStateError
from kop.domain.errors.user import UserStatusTransitionError
from kop.presentation.api.errors import CsrfValidationError, MissingTraceIdError
from kop.presentation.api.security.session_cookie import SESSION_COOKIE_NAME


_ERROR_STATUS_CODE: Final[Mapping[type[AppError], int]] = MappingProxyType(
    {
        ValidationError: status.HTTP_400_BAD_REQUEST,
        DomainError: status.HTTP_400_BAD_REQUEST,
        PostStateError: status.HTTP_409_CONFLICT,
        DeliveryStateError: status.HTTP_409_CONFLICT,
        UserStatusTransitionError: status.HTTP_409_CONFLICT,
        MissingTraceIdError: status.HTTP_400_BAD_REQUEST,
        CsrfValidationError: status.HTTP_403_FORBIDDEN,
        UnknownMediaReferenceError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        MediaTooLargeError: status.HTTP_413_CONTENT_TOO_LARGE,
        UnsupportedMediaError: status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        UnsupportedChannelTypeError: status.HTTP_400_BAD_REQUEST,
        ChannelPermanentError: status.HTTP_422_UNPROCESSABLE_CONTENT,
        ChannelTransientError: status.HTTP_503_SERVICE_UNAVAILABLE,
        ChannelRateLimitedError: status.HTTP_503_SERVICE_UNAVAILABLE,
        NotFoundError: status.HTTP_404_NOT_FOUND,
        AlreadyExistsError: status.HTTP_409_CONFLICT,
        ConflictError: status.HTTP_409_CONFLICT,
        AuthenticationError: status.HTTP_401_UNAUTHORIZED,
        AccessDeniedError: status.HTTP_403_FORBIDDEN,
        InternalError: status.HTTP_500_INTERNAL_SERVER_ERROR,
        UnexpectedError: status.HTTP_500_INTERNAL_SERVER_ERROR,
        AppError: status.HTTP_500_INTERNAL_SERVER_ERROR,
    },
)

# RFC 9110 requires a challenge on every 401.
_UNAUTHORIZED_HEADERS: Final[Mapping[str, str]] = MappingProxyType(
    {"WWW-Authenticate": f'Cookie realm="kop", cookie-name="{SESSION_COOKIE_NAME}"'},
)

_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)


class ErrorResponse(BaseModel):
    status_code: int
    code: str
    message: str
    detail: dict[str, Any] = {}


async def error_handler(
    _request: Request, exception: Exception, *, debug: bool = False
) -> Response:
    error: AppError = exception if isinstance(exception, AppError) else UnexpectedError()
    error_status_code: int = _get_error_status_code(error)

    error_response: dict[str, Any] = ErrorResponse(
        status_code=error_status_code,
        code=error.code,
        message=str(error),
        detail=error.context,
    ).model_dump(mode="json")

    _log_error(exception, error_status_code, error_response)

    if debug and not isinstance(exception, AppError):
        return PlainTextResponse(
            "".join(format_exception(exception)), status_code=error_status_code
        )

    return JSONResponse(
        status_code=error_status_code,
        content=error_response,
        headers=_unauthorized_headers(error_status_code),
    )


def _get_error_status_code(exception: AppError) -> int:
    for cls in type(exception).mro():
        if cls in _ERROR_STATUS_CODE:
            return _ERROR_STATUS_CODE[cls]
    return status.HTTP_500_INTERNAL_SERVER_ERROR


def _unauthorized_headers(error_status_code: int) -> dict[str, str] | None:
    if error_status_code != status.HTTP_401_UNAUTHORIZED:
        return None
    return dict(_UNAUTHORIZED_HEADERS)


def _log_error(
    exception: Exception,
    error_status_code: int,
    error_response: dict[str, Any],
) -> None:
    if error_status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        _logger.error("request.failed", exc_info=exception, **error_response)
        return

    _logger.warning("request.failed", **error_response)
