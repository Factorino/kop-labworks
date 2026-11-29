from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.errors.user import UserNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import UserId
from kop.domain.value_objects.password import PasswordHash, PlainPassword


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class ResetPasswordBody(DTO):
    new_password: str


class ResetPasswordRequest(ResetPasswordBody):
    user_id: UserId


class ResetPassword(Interactor[ResetPasswordRequest, None]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        user_repository: IUserRepository,
        password_hasher: IPasswordHasher,
        session_provider: ISessionProvider,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._user_repo: IUserRepository = user_repository
        self._hasher: IPasswordHasher = password_hasher
        self._sessions: ISessionProvider = session_provider
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: ResetPasswordRequest) -> None:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_STAFF)

        user: User | None = await self._user_repo.find_by_id(request.user_id)
        if user is None:
            raise UserNotFoundError(value=request.user_id)

        password = PlainPassword(value=request.new_password)
        password_hash: PasswordHash = await self._hasher.hash(password)
        await self._sessions.revoke_all(user.id)
        user.change_password(password_hash)
        await self._user_repo.update(user)
        await self._txm.commit()
