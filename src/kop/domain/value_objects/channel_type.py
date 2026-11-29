import re
from typing import ClassVar, override

from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.base import ValueObject, value_object


@value_object
class ChannelType(ValueObject):
    _PATTERN: ClassVar[re.Pattern[str]] = re.compile(r"^[a-z][a-z0-9_]{1,31}$")

    value: str

    @override
    def __str__(self) -> str:
        return self.value

    @override
    def _normalize(self) -> None:
        self._set("value", self.value.strip().lower())

    @override
    def _validate(self) -> None:
        if not self._PATTERN.match(self.value):
            raise ValidationError(
                subject=self._type_name,
                reason="must be 2-32 lowercase latin letters, digits or '_'",
            )
