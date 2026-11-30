from typing import ClassVar

from kop.domain.errors.base import AppError, error


@error
class CsrfValidationError(AppError):
    code: ClassVar[str] = "csrf_validation_error"
    msg: str = "CSRF validation failed: {reason}"

    reason: str


@error
class MissingTraceIdError(AppError):
    code: ClassVar[str] = "missing_trace_id_error"
    msg: str = "The {header} header is required"

    header: str
