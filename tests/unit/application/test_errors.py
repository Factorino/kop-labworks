# --- UNIT: Conflict and error details ---------------------------------------

from typing import Any

import pytest

from kop.application.errors.channel import ChannelAlreadyExistsError
from kop.application.errors.common import AlreadyExistsError
from kop.application.errors.post import SlugAlreadyExistsError
from kop.application.errors.status_code import StatusCode
from kop.application.errors.user import UsernameAlreadyExistsError


# UNIT-79
def test_already_exists_error_keeps_named_criteria_and_formats_custom_message() -> None:
    criteria: dict[str, Any] = {"type": "telegram", "destination": 42}
    error: AlreadyExistsError = AlreadyExistsError(
        entity="Channel",
        msg="{entity} of type {type} for {destination} already exists",
        **criteria,
    )
    error.add_note("Additional diagnostic detail")

    assert error.context == {"entity": "Channel", **criteria}
    assert error.args == ("Channel of type telegram for 42 already exists",)
    assert error.code == StatusCode.ALREADY_EXISTS_ERROR
    assert str(AlreadyExistsError(entity="Channel")) == "Channel already exists"


# UNIT-80
@pytest.mark.parametrize("key", ["fmt", "code"])
def test_already_exists_error_rejects_reserved_criteria(key: str) -> None:
    with pytest.raises(TypeError, match=r"reserved attributes"):
        AlreadyExistsError(entity="Channel", **{key: "criterion"})


# UNIT-81
@pytest.mark.parametrize(
    ("error", "expected_context", "message"),
    [
        (
            UsernameAlreadyExistsError(username="editor"),
            {"entity": "User", "username": "editor"},
            "User with username=editor already exists",
        ),
        (
            SlugAlreadyExistsError(slug="new-post"),
            {"entity": "Post", "slug": "new-post"},
            "Post with slug=new-post already exists",
        ),
        (
            ChannelAlreadyExistsError(type="telegram", destination="42"),
            {"entity": "Channel", "type": "telegram", "destination": "42"},
            "Channel of type telegram for 42 already exists",
        ),
    ],
    ids=(
        "username",
        "slug",
        "channel-destination",
    ),
)
def test_specialized_conflicts_keep_their_typed_fields_and_templates(
    error: AlreadyExistsError,
    expected_context: dict[str, str],
    message: str,
) -> None:
    assert error.context == expected_context
    assert str(error) == message
