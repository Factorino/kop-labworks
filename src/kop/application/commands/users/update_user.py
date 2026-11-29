from typing import override

from kop.application.commands.users.common import lock_staff_target
from kop.application.common.sentinel import NOTSET, MaybeSet, is_set
from kop.application.dto.base import DTO
from kop.application.dto.views.user import UserView
from kop.application.errors.auth import SelfModificationError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.enums.permission import Permission
from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.identifiers import UserId


class UpdateUserBody(DTO):
    role: MaybeSet[UserRole] = NOTSET
    status: MaybeSet[UserStatus] = NOTSET


class UpdateUserRequest(UpdateUserBody):
    user_id: UserId


class UpdateUserResponse(DTO):
    user: UserView


class UpdateUser(Interactor[UpdateUserRequest, UpdateUserResponse]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        user_repository: IUserRepository,
        session_provider: ISessionProvider,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._user_repo: IUserRepository = user_repository
        self._sessions: ISessionProvider = session_provider
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: UpdateUserRequest) -> UpdateUserResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_STAFF)

        if actor.id == request.user_id:
            raise SelfModificationError

        async with self._txm.transaction():
            user: User = await lock_staff_target(
                self._user_repo,
                self._access,
                actor_id=actor.id,
                target_id=request.user_id,
            )
            if self._apply(user, request):
                await self._sessions.revoke_all(user.id)
                await self._user_repo.update(user)

        user_view: UserView = UserView.from_domain(user)
        return UpdateUserResponse(user=user_view)

    @staticmethod
    def _apply(user: User, request: UpdateUserRequest) -> bool:
        changed: bool = False

        if is_set(request.role) and request.role != user.role:
            user.change_role(request.role)
            changed = True

        if is_set(request.status) and request.status is not user.status:
            if request.status is UserStatus.BLOCKED:
                user.block()
            else:
                user.unblock()
            changed = True

        return changed
