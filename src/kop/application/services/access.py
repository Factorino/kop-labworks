from kop.application.errors.auth import AccessDeniedError
from kop.domain.entities.user import User
from kop.domain.enums.permission import Permission
from kop.domain.services.permission import PermissionService


class AccessService:
    def __init__(self, permission_service: PermissionService) -> None:
        self._permissions: PermissionService = permission_service

    def permissions_of(self, actor: User) -> Permission:
        if not actor.is_active:
            return Permission.NONE
        return self._permissions.granted(actor.role)

    def require(self, actor: User, permission: Permission) -> None:
        if not actor.is_active or permission not in self.permissions_of(actor):
            raise AccessDeniedError
