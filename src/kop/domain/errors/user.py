from typing import ClassVar

from kop.domain.errors.base import DomainError, error
from kop.domain.errors.status_code import StatusCode


@error
class UserStatusTransitionError(DomainError):
    code: ClassVar[str] = StatusCode.USER_STATUS_TRANSITION_ERROR
    msg: str = "Cannot change user status from {current} to {target}"

    current: str
    target: str
