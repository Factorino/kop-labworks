# --- UNIT: Account roles, permissions and lifecycle -------------------------

from collections.abc import Mapping
from datetime import datetime
from types import MappingProxyType
from typing import Final
from uuid import uuid4

import pytest

from kop.domain.entities.user import ASSIGNABLE_ROLES, User, UserId
from kop.domain.enums.permission import Permission
from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.errors.common import ValidationError
from kop.domain.errors.user import UserStatusTransitionError
from kop.domain.services.permission import PermissionService
from kop.domain.value_objects.password import PasswordHash
from kop.domain.value_objects.username import Username


_USERNAME: Final[str] = "moderator"
_NORMALIZED_USERNAME: Final[str] = "admin"
_PADDED_USERNAME: Final[str] = f"  {_NORMALIZED_USERNAME.capitalize()}  "
_UPPERCASE_USERNAME: Final[str] = _NORMALIZED_USERNAME.upper()
_MAX_USERNAME_LENGTH: Final[int] = 50
_USERNAME_PARAMETER: Final[str] = "value"
_INVALID_USERNAMES: Final[tuple[str, ...]] = (
    "ab",
    "a" * (_MAX_USERNAME_LENGTH + 1),
    "with space",
    "with.dot",
    "кириллица",
    "",
)
_USERNAME_ERROR: Final[str] = "Username"
_ROLE_ERROR: Final[str] = r"Invalid User\.role"

_EMPTY_ROLE: Final[UserRole] = UserRole(0)
_ROLE_PARAMETER: Final[str] = "role"
_PERMISSION_PARAMETERS: Final[tuple[str, str, str]] = (_ROLE_PARAMETER, "permission", "expected")
_EXPECTED_ASSIGNABLE_ROLES: Final[tuple[UserRole, ...]] = (UserRole.MODERATOR, UserRole.ADMIN)
_UNASSIGNABLE_ROLES: Final[tuple[UserRole, ...]] = (_EMPTY_ROLE, UserRole.STAFF)
_PERMISSION_CASES: Final[tuple[tuple[UserRole, Permission, bool], ...]] = (
    (UserRole.ADMIN, Permission.MANAGE_STAFF, True),
    (UserRole.ADMIN, Permission.DELETE_POSTS, True),
    (UserRole.MODERATOR, Permission.MANAGE_POSTS, True),
    (UserRole.MODERATOR, Permission.VIEW_DRAFTS, True),
    (UserRole.MODERATOR, Permission.MANAGE_STAFF, False),
    (UserRole.MODERATOR, Permission.DELETE_POSTS, False),
    (_EMPTY_ROLE, Permission.VIEW_DRAFTS, False),
)
_CUSTOM_PERMISSION: Final[Permission] = Permission.MANAGE_STAFF
_CUSTOM_GRANTS: Final[Mapping[UserRole, Permission]] = MappingProxyType(
    {UserRole.MODERATOR: _CUSTOM_PERMISSION},
)
_INVALID_TRANSITION_CONTEXT: Final[Mapping[str, UserStatus]] = MappingProxyType(
    {"current": UserStatus.ACTIVE, "target": UserStatus.ACTIVE},
)
_PASSWORD_HASH: Final[PasswordHash] = PasswordHash(b"hash")
_NEW_HASH_TEXT: Final[str] = "another"
_NEW_PASSWORD_HASH: Final[PasswordHash] = PasswordHash(_NEW_HASH_TEXT.encode())


@pytest.fixture
def user(fixed_time: datetime) -> User:
    return _make_user(fixed_time, UserRole.MODERATOR)


# --- Username ----------------------------------------------------------------


# UNIT-44
def test_username_is_lowercased_and_trimmed() -> None:
    assert Username(value=_PADDED_USERNAME).value == _NORMALIZED_USERNAME
    assert Username(value=_UPPERCASE_USERNAME) == Username(value=_NORMALIZED_USERNAME)


# UNIT-45
@pytest.mark.parametrize(
    _USERNAME_PARAMETER,
    _INVALID_USERNAMES,
    ids=("too-short", "too-long", "space", "dot", "non-ascii", "empty"),
)
def test_username_rejects_what_cannot_be_signed_in_with(value: str) -> None:
    with pytest.raises(ValidationError, match=_USERNAME_ERROR):
        Username(value=value)


# --- Roles and permissions ---------------------------------------------------


# UNIT-46
def test_staff_groups_the_assignable_roles() -> None:
    assert UserRole.STAFF is UserRole.MODERATOR | UserRole.ADMIN
    assert frozenset(_EXPECTED_ASSIGNABLE_ROLES) == ASSIGNABLE_ROLES


# UNIT-47
@pytest.mark.parametrize(
    _PERMISSION_PARAMETERS,
    _PERMISSION_CASES,
    ids=(
        "admin-manages-staff",
        "admin-deletes-posts",
        "moderator-manages-posts",
        "moderator-views-drafts",
        "moderator-cannot-manage-staff",
        "moderator-cannot-delete-posts",
        "no-role-cannot-view-drafts",
    ),
)
def test_permissions_granted_to_each_role(
    role: UserRole,
    permission: Permission,
    *,
    expected: bool,
) -> None:
    assert PermissionService().has(role, permission) is expected


# UNIT-48
def test_a_composite_role_is_granted_what_its_members_are() -> None:
    granted: Permission = PermissionService().granted(UserRole.STAFF)

    assert granted is Permission.ALL


# UNIT-49
def test_grants_are_a_value_a_test_can_replace() -> None:
    service: PermissionService = PermissionService(_CUSTOM_GRANTS)

    assert service.has(UserRole.MODERATOR, _CUSTOM_PERMISSION)
    assert not service.has(UserRole.ADMIN, _CUSTOM_PERMISSION)


# --- The account itself ------------------------------------------------------


# UNIT-50
@pytest.mark.parametrize(_ROLE_PARAMETER, _EXPECTED_ASSIGNABLE_ROLES, ids=("moderator", "admin"))
def test_an_account_can_hold_any_assignable_role(role: UserRole, fixed_time: datetime) -> None:
    assert _make_user(fixed_time, role).role is role


# UNIT-51
@pytest.mark.parametrize(
    _ROLE_PARAMETER, _UNASSIGNABLE_ROLES, ids=("empty-role", "composite-role")
)
def test_an_account_cannot_hold_a_role_that_is_not_assignable(
    role: UserRole,
    fixed_time: datetime,
    user: User,
) -> None:
    with pytest.raises(ValidationError, match=_ROLE_ERROR):
        _make_user(fixed_time, role)

    with pytest.raises(ValidationError, match=_ROLE_ERROR):
        user.change_role(role)


# UNIT-52
def test_blocking_and_unblocking_an_account(user: User) -> None:
    user.block()
    assert user.status is UserStatus.BLOCKED
    assert not user.is_active

    user.unblock()
    assert user.is_active


# UNIT-53
def test_a_status_cannot_change_into_itself(user: User) -> None:
    blocked: pytest.ExceptionInfo[UserStatusTransitionError]
    with pytest.raises(UserStatusTransitionError) as blocked:
        user.unblock()

    assert blocked.value.context == _INVALID_TRANSITION_CONTEXT

    user.block()

    with pytest.raises(UserStatusTransitionError):
        user.block()


# UNIT-54
def test_the_password_hash_is_replaced_and_never_shown(user: User) -> None:
    user.change_password(_NEW_PASSWORD_HASH)

    assert user.password_hash == _NEW_PASSWORD_HASH
    assert _NEW_HASH_TEXT not in repr(user)


def _make_user(created_at: datetime, role: UserRole) -> User:
    return User(
        id=UserId(uuid4()),
        username=Username(value=_USERNAME),
        password_hash=_PASSWORD_HASH,
        role=role,
        created_at=created_at,
    )
