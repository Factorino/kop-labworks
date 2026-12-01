# --- UNIT: Account requests and permission views ----------------------------

from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import pytest

from kop.application.commands.users.create_user import CreateUserRequest
from kop.application.commands.users.update_user import UpdateUserRequest
from kop.application.common.sentinel import NOTSET
from kop.application.dto.views.user import CurrentUserView
from kop.application.errors.auth import AccessDeniedError
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.enums.permission import Permission
from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.identifiers import UserId
from kop.domain.services.permission import PermissionService
from kop.domain.value_objects.password import PasswordHash
from kop.domain.value_objects.username import Username


_USER_ID: Final[UserId] = UserId(UUID(int=1))
_NOW: Final[datetime] = datetime(2026, 1, 1, tzinfo=UTC)


# UNIT-61
def test_user_requests_use_typed_roles_and_preserve_omitted_updates() -> None:
    request: CreateUserRequest = CreateUserRequest(username="editor", password="test-password")

    assert request.role is UserRole.MODERATOR
    assert UpdateUserRequest(user_id=_USER_ID, role=UserRole.ADMIN).role is UserRole.ADMIN
    assert UpdateUserRequest(user_id=_USER_ID).role is NOTSET


# UNIT-62
@pytest.mark.parametrize(
    ("status", "names"),
    [
        (UserStatus.ACTIVE, ("view_drafts", "manage_posts", "manage_media")),
        (UserStatus.BLOCKED, ()),
    ],
    ids=(
        "active-moderator",
        "blocked-moderator",
    ),
)
def test_current_user_view_exposes_names_for_effective_permissions(
    status: UserStatus,
    names: tuple[str, ...],
) -> None:
    user: User = User(
        id=_USER_ID,
        username=Username(value="editor"),
        password_hash=PasswordHash(b"hash"),
        role=UserRole.MODERATOR,
        status=status,
        created_at=_NOW,
    )
    access: AccessService = AccessService(PermissionService())

    view: CurrentUserView = CurrentUserView.from_user(user, access.permissions_of(user))

    assert view.role == "moderator"
    assert view.permissions == names

    with pytest.raises(AccessDeniedError):
        access.require(user, Permission.MANAGE_STAFF)
