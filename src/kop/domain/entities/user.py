from collections.abc import Mapping
from dataclasses import field
from datetime import datetime
from types import MappingProxyType
from typing import Final

from kop.domain.entities.base import Entity, entity
from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.errors.common import ValidationError
from kop.domain.errors.user import UserStatusTransitionError
from kop.domain.identifiers import UserId
from kop.domain.value_objects.password import PasswordHash
from kop.domain.value_objects.username import Username


__all__: list[str] = ["ASSIGNABLE_ROLES", "User", "UserId"]


ASSIGNABLE_ROLES: Final[frozenset[UserRole]] = frozenset(UserRole.STAFF)


@entity
class User(Entity[UserId]):
    username: Username
    password_hash: PasswordHash = field(repr=False)

    role: UserRole
    status: UserStatus = UserStatus.ACTIVE

    created_at: datetime

    def __post_init__(self) -> None:
        self._validate_role(self.role)

    @staticmethod
    def _validate_role(role: UserRole) -> None:
        if role not in ASSIGNABLE_ROLES:
            raise ValidationError(subject="User.role", reason="must be a single staff role")

    @property
    def is_active(self) -> bool:
        return self.status is UserStatus.ACTIVE

    def change_username(self, username: Username) -> None:
        self.username = username

    def change_password(self, password_hash: PasswordHash) -> None:
        self.password_hash = password_hash

    def change_role(self, role: UserRole) -> None:
        self._validate_role(role)
        self.role = role

    def block(self) -> None:
        self._transition(UserStatus.BLOCKED)

    def unblock(self) -> None:
        self._transition(UserStatus.ACTIVE)

    def _transition(self, target: UserStatus) -> None:
        if target not in _STATUS_TRANSITIONS[self.status]:
            raise UserStatusTransitionError(current=self.status, target=target)
        self.status = target


_STATUS_TRANSITIONS: Final[Mapping[UserStatus, frozenset[UserStatus]]] = MappingProxyType(
    {
        UserStatus.ACTIVE: frozenset({UserStatus.BLOCKED}),
        UserStatus.BLOCKED: frozenset({UserStatus.ACTIVE}),
    },
)
