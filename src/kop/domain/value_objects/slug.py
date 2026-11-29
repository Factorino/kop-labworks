import re
from typing import ClassVar, override

from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.base import ValueObject, value_object


@value_object
class Slug(ValueObject):
    _MAX_LENGTH: ClassVar[int] = 120
    _PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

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
        if len(self.value) > self._MAX_LENGTH:
            raise ValidationError(
                subject=self._type_name,
                reason=f"must not exceed {self._MAX_LENGTH} characters",
            )

    def _validate_characters(self) -> None:
        if not self._PATTERN.match(self.value):
            raise ValidationError(
                subject=self._type_name,
                reason="may only contain lowercase latin letters and digits separated by '-'",
            )
