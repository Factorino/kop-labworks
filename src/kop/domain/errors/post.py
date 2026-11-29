from typing import ClassVar

from kop.domain.errors.base import DomainError, error
from kop.domain.errors.status_code import StatusCode


@error
class PostStateError(DomainError):
    code: ClassVar[str] = StatusCode.POST_STATE_ERROR
    msg: str = "Cannot {action} a post that is {status}"

    action: str
    status: str


@error
class PostDeletedError(PostStateError):
    code: ClassVar[str] = StatusCode.POST_DELETED_ERROR
    msg: str = "Post has been deleted"

    action: str = "change"
    status: str = "deleted"


@error
class EmptyPostError(PostStateError):
    code: ClassVar[str] = StatusCode.EMPTY_POST_ERROR
    msg: str = "A post without content cannot be published"

    action: str = "publish"
    status: str = "empty"
