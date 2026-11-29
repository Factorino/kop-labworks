import re
from typing import ClassVar, override

from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.base import ValueObject, value_object


@value_object
class PostTitle(ValueObject):
    _MAX_LENGTH: ClassVar[int] = 200
    _WHITESPACE: ClassVar[re.Pattern[str]] = re.compile(r"\s+")

    value: str

    @override
    def __str__(self) -> str:
        return self.value

    @override
    def _normalize(self) -> None:
        self._set("value", self._WHITESPACE.sub(" ", self.value).strip())

    @override
    def _validate(self) -> None:
        if not self.value:
            raise ValidationError(subject=self._type_name, reason="must not be empty")
        if len(self.value) > self._MAX_LENGTH:
            raise ValidationError(
                subject=self._type_name,
                reason=f"must not exceed {self._MAX_LENGTH} characters",
            )
