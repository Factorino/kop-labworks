from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from kop.domain.enums.permission import Permission
from kop.domain.enums.user_role import UserRole


DEFAULT_GRANTS: Final[Mapping[UserRole, Permission]] = MappingProxyType(
    {
        UserRole.MODERATOR: Permission.EDIT_CONTENT,
        UserRole.ADMIN: Permission.ALL,
    },
)


class PermissionService:
    def __init__(self, grants: Mapping[UserRole, Permission] = DEFAULT_GRANTS) -> None:
        self._grants: Mapping[UserRole, Permission] = grants

    def granted(self, role: UserRole) -> Permission:
        permissions: Permission = Permission.NONE
        for member in role:
            permissions |= self._grants.get(member, Permission.NONE)
        return permissions

    def has(self, role: UserRole, required: Permission) -> bool:
        return required in self.granted(role)
