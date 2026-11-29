from typing import ClassVar

from kop.application.errors.common import AlreadyExistsError, ConflictError, NotFoundError
from kop.application.errors.status_code import StatusCode
from kop.domain.errors.base import error


@error
class PostNotFoundError(NotFoundError):
    entity: str = "Post"


@error
class SlugAlreadyExistsError(AlreadyExistsError):
    msg: str = "{entity} with slug={slug} already exists"

    entity: str = "Post"
    slug: str


@error
class StaleRevisionError(ConflictError):
    code: ClassVar[str] = StatusCode.STALE_REVISION_ERROR
    msg: str = (
        "{entity} was changed by someone else (now at revision {actual}, "
        "you edited revision {expected}); reload it before saving"
    )

    entity: str = "Post"
    reason: str = "has a newer revision"
    expected: int
    actual: int
