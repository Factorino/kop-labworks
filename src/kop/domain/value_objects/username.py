import re
from typing import ClassVar, override

from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.base import ValueObject, value_object


@value_object
class Username(ValueObject):
    _MIN_LENGTH: ClassVar[int] = 3
    _MAX_LENGTH: ClassVar[int] = 50

    _PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"^[a-zA-Z0-9_-]+$")

    value: str

    @override
    def __str__(self) -> str:
        return self.value

    @override
    def _normalize(self) -> None:
        self._set("value", self.value.strip().lower())

    @override
    def _validate(self) -> None:
        self._validate_length()
        self._validate_characters()

    def _validate_length(self) -> None:
        if len(self.value) < self._MIN_LENGTH:
            raise ValidationError(
                subject=self._type_name,
                reason=f"must be at least {self._MIN_LENGTH} characters long",
            )
        if len(self.value) > self._MAX_LENGTH:
            raise ValidationError(
                subject=self._type_name,
                reason=f"must not exceed {self._MAX_LENGTH} characters",
            )

    def _validate_characters(self) -> None:
        if not self._PATTERN.match(self.value):
            raise ValidationError(
                subject=self._type_name,
                reason="may only contain letters, digits, '_' and '-'",
            )
