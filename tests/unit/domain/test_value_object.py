# --- UNIT: Value object definitions and validation --------------------------

from dataclasses import FrozenInstanceError
from typing import Final, override

import pytest

from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.base import ValueObject, value_object


_TITLE: Final[str] = "a"
_OTHER_TITLE: Final[str] = "b"
_PADDED_TITLE: Final[str] = f" {_TITLE} "
_WHITESPACE_ONLY: Final[str] = " "
_VALUE_FIELD: Final[str] = "value"
_ABSTRACT_OBJECT_ERROR: Final[str] = "cannot be instantiated directly"
_UNDECORATED_OBJECT_ERROR: Final[str] = "missing the @value_object decorator"
_MISSING_FIELDS_ERROR: Final[str] = "at least one field"
_EMPTY_TITLE_ERROR: Final[str] = "must not be empty"


@value_object
class Title(ValueObject):
    value: str

    @override
    def _normalize(self) -> None:
        self._set(_VALUE_FIELD, self.value.strip())

    @override
    def _validate(self) -> None:
        if not self.value:
            raise ValidationError(subject=self._type_name, reason=_EMPTY_TITLE_ERROR)


class Undecorated(ValueObject):
    value: str


# UNIT-55
def test_base_value_object_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError, match=_ABSTRACT_OBJECT_ERROR):
        ValueObject()


# UNIT-56
def test_subclass_without_decorator_is_rejected() -> None:
    with pytest.raises(TypeError, match=_UNDECORATED_OBJECT_ERROR):
        Undecorated()


# UNIT-57
def test_value_object_without_fields_is_rejected() -> None:
    with pytest.raises(TypeError, match=_MISSING_FIELDS_ERROR):

        @value_object
        class Empty(ValueObject):
            pass


# UNIT-58
def test_value_objects_compare_by_value() -> None:
    title: Title = Title(value=_TITLE)

    assert Title(value=_PADDED_TITLE) == title
    assert title != Title(value=_OTHER_TITLE)


# UNIT-59
def test_value_is_normalized_before_validation() -> None:
    with pytest.raises(ValidationError, match=_EMPTY_TITLE_ERROR):
        Title(value=_WHITESPACE_ONLY)


# UNIT-60
def test_value_object_is_immutable() -> None:
    title: Title = Title(value=_TITLE)

    with pytest.raises(FrozenInstanceError):
        title.value = _OTHER_TITLE  # type: ignore[misc]
