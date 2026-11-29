from typing import Any, ClassVar, override

from kop.application.errors.base import ApplicationError
from kop.application.errors.status_code import StatusCode
from kop.domain.errors.base import AppError, error


@error
class NotFoundError(ApplicationError):
    code: ClassVar[str] = StatusCode.NOT_FOUND_ERROR
    msg: str = "{entity} with {field}={value} not found"

    entity: str
    field: str = "id"
    value: Any


@error
class AlreadyExistsError(ApplicationError):
    code: ClassVar[str] = StatusCode.ALREADY_EXISTS_ERROR
    msg: str = "{entity} already exists"

    entity: str

    def __init__(self, *, entity: str, msg: str | None = None, **criteria: Any) -> None:
        if reserved := criteria.keys() & (self._RESERVED_ATTRS | {"code"}):
            raise TypeError(f"Criteria {sorted(reserved)} are reserved attributes of the error")

        self.entity = entity
        self._criteria: dict[str, Any] = criteria
        super().__init__(msg=self.msg if msg is None else msg)

    @property
    @override
    def context(self) -> dict[str, Any]:
        # Decorated subclasses have their own generated initializer and fields.
        criteria: dict[str, Any] = getattr(self, "_criteria", {})
        return super().context | criteria


@error
class ConflictError(ApplicationError):
    code: ClassVar[str] = StatusCode.CONFLICT_ERROR
    msg: str = "{entity} {reason}"

    entity: str
    reason: str = "conflicts with existing data"


@error
class InternalError(ApplicationError):
    code: ClassVar[str] = StatusCode.INTERNAL_ERROR
    msg: str = "An internal error occurred"


@error
class UnexpectedError(AppError):
    code: ClassVar[str] = StatusCode.UNEXPECTED_ERROR
    msg: str = "An unexpected error occurred"
