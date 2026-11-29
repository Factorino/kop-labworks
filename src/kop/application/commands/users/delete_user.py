from typing import TYPE_CHECKING, override

from kop.application.commands.users.common import lock_staff_target
from kop.application.dto.base import DTO
from kop.application.errors.auth import AccountDisabledError
from kop.application.errors.user import UserNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import UserId


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class DeleteUserRequest(DTO):
    user_id: UserId


class DeleteUser(Interactor[DeleteUserRequest, None]):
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
        self._users: IUserRepository = user_repository
        self._sessions: ISessionProvider = session_provider
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: DeleteUserRequest) -> None:
        actor: User = await self._idp.get_current_user()
        deleting_own_account: bool = actor.id == request.user_id
        if not deleting_own_account:
            self._access.require(actor, Permission.MANAGE_STAFF)

        async with self._txm.transaction():
            if deleting_own_account:
                target: User | None = await self._users.find_by_id(actor.id, for_update=True)
                if target is None:
                    raise UserNotFoundError(value=actor.id)
                if not target.is_active:
                    raise AccountDisabledError
            else:
                target = await lock_staff_target(
                    self._users,
                    self._access,
                    actor_id=actor.id,
                    target_id=request.user_id,
                )

            await self._users.delete(target)
            await self._txm.flush()
            await self._sessions.revoke_all(target.id)
