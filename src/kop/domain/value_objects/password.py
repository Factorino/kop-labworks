import re
from typing import ClassVar, NewType, override

from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.base import ValueObject, value_object


PasswordHash = NewType("PasswordHash", bytes)


@value_object
class PlainPassword(ValueObject):
    _MIN_LENGTH: ClassVar[int] = 12
    _MAX_LENGTH: ClassVar[int] = 128

    _LOWERCASE: ClassVar[re.Pattern[str]] = re.compile(r"[a-z]")
    _UPPERCASE: ClassVar[re.Pattern[str]] = re.compile(r"[A-Z]")
    _DIGIT: ClassVar[re.Pattern[str]] = re.compile(r"[0-9]")

    value: str

    @override
    def __repr__(self) -> str:
        return f"{type(self).__name__}(value='***')"

    @override
    def __str__(self) -> str:
        return "***"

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
        if not self._LOWERCASE.search(self.value):
            raise ValidationError(
                subject=self._type_name, reason="must contain a lowercase letter"
            )
        if not self._UPPERCASE.search(self.value):
            raise ValidationError(
                subject=self._type_name,
                reason="must contain an uppercase letter",
            )
        if not self._DIGIT.search(self.value):
            raise ValidationError(subject=self._type_name, reason="must contain a digit")
