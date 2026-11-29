from typing import ClassVar

from kop.domain.errors.base import DomainError, error
from kop.domain.errors.status_code import StatusCode


@error
class DeliveryStateError(DomainError):
    code: ClassVar[str] = StatusCode.DELIVERY_STATE_ERROR
    msg: str = "Cannot {action} a delivery that is {state}"

    action: str
    state: str
