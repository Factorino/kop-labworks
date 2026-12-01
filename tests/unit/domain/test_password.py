# --- UNIT: Password validation and representation ---------------------------

from typing import Final

import pytest

from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.password import PlainPassword


_VALID_PASSWORD: Final[str] = "Str0ng-Password"
_PADDED_PASSWORD: Final[str] = "  Sp Aced Pa55  "
_VALID_PREFIX: Final[str] = "A1"
_FILLER: Final[str] = "a"
_MIN_LENGTH: Final[int] = 12
_MAX_LENGTH: Final[int] = 128
_VALIDATION_ERROR: Final[str] = "Invalid PlainPassword"
_VALUE_PARAMETER: Final[str] = "value"
_DISPLAY_FORMAT: Final[str] = "{password} {password!r}"
_INVALID_PASSWORDS: Final[tuple[str, ...]] = (
    _VALID_PREFIX + _FILLER * (_MIN_LENGTH - len(_VALID_PREFIX) - 1),
    _VALID_PREFIX + _FILLER * (_MAX_LENGTH - len(_VALID_PREFIX) + 1),
    "nouppercase1!",
    "NOLOWERCASE1!",
    "NoDigitsHereAtAll",
)


# UNIT-37
def test_a_password_is_kept_exactly_as_it_was_typed() -> None:
    password: PlainPassword = PlainPassword(value=_PADDED_PASSWORD)

    assert password.value == _PADDED_PASSWORD


# UNIT-38
@pytest.mark.parametrize(
    _VALUE_PARAMETER,
    _INVALID_PASSWORDS,
    ids=("too-short", "too-long", "missing-uppercase", "missing-lowercase", "missing-digit"),
)
def test_a_password_below_the_policy_is_refused(value: str) -> None:
    with pytest.raises(ValidationError, match=_VALIDATION_ERROR):
        PlainPassword(value=value)


# UNIT-39
def test_a_password_never_appears_in_its_own_text() -> None:
    password: PlainPassword = PlainPassword(value=_VALID_PASSWORD)

    assert _VALID_PASSWORD not in repr(password)
    assert _VALID_PASSWORD not in str(password)
    assert _VALID_PASSWORD not in _DISPLAY_FORMAT.format(password=password)
