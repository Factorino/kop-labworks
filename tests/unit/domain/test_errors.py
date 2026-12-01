# --- UNIT: Domain error definitions -----------------------------------------

from collections.abc import Mapping
from types import MappingProxyType
from typing import ClassVar, Final

import pytest

from kop.domain.errors.base import AppError, DomainError, error
from kop.domain.errors.common import ValidationError


_SUBJECT: Final[str] = "title"
_REASON: Final[str] = "must not be empty"
_FORMATTED_MESSAGE: Final[str] = f"Invalid {_SUBJECT}: {_REASON}"
_EXPECTED_CONTEXT: Final[Mapping[str, str]] = MappingProxyType(
    {"subject": _SUBJECT, "reason": _REASON},
)
_DIAGNOSTIC_NOTE: Final[str] = "Diagnostic note"
_LITERAL_MESSAGE: Final[str] = "literal {braces}"
_VALIDATION_CODE: Final[str] = "validation_error"
_DOMAIN_CODE: Final[str] = "domain_error"

_UNKNOWN_FIELD_TEMPLATE: Final[str] = "{missing} happened"
_UNKNOWN_FIELD_ERROR: Final[str] = r"refers to \['missing'\]"
_KIND_MESSAGE: Final[str] = "kind message"
_SUBJECT_MESSAGE: Final[str] = "subject message"
_INHERITED_CODE: Final[str] = "inherits_only"
_SHADOWED_TEMPLATE_ERROR: Final[str] = "order the bases"


# UNIT-31
def test_message_is_formatted_from_fields() -> None:
    exception: ValidationError = ValidationError(subject=_SUBJECT, reason=_REASON)

    assert str(exception) == _FORMATTED_MESSAGE
    assert exception.args == (_FORMATTED_MESSAGE,)


# UNIT-32
def test_context_holds_fields_without_reserved_attributes() -> None:
    exception: ValidationError = ValidationError(subject=_SUBJECT, reason=_REASON)
    exception.add_note(_DIAGNOSTIC_NOTE)

    assert exception.context == _EXPECTED_CONTEXT


# UNIT-33
def test_unformatted_message_is_kept_verbatim() -> None:
    exception: AppError = AppError(msg=_LITERAL_MESSAGE, fmt=False)

    assert str(exception) == _LITERAL_MESSAGE


# UNIT-34
def test_code_identifies_the_error_class() -> None:
    assert ValidationError(subject=_SUBJECT).code == _VALIDATION_CODE
    assert DomainError().code == _DOMAIN_CODE


# UNIT-35
def test_template_referring_to_unknown_field_is_rejected() -> None:
    with pytest.raises(TypeError, match=_UNKNOWN_FIELD_ERROR):

        @error
        class BrokenError(DomainError):
            msg: str = _UNKNOWN_FIELD_TEMPLATE


# UNIT-36
def test_shadowed_template_of_later_base_is_rejected() -> None:
    @error
    class KindError(DomainError):
        msg: str = _KIND_MESSAGE

    @error
    class SubjectError(DomainError):
        msg: str = _SUBJECT_MESSAGE

    @error
    class InheritsOnlyError(SubjectError):
        code: ClassVar[str] = _INHERITED_CODE

    with pytest.raises(TypeError, match=_SHADOWED_TEMPLATE_ERROR):

        @error
        class CombinedError(InheritsOnlyError, KindError):
            pass
