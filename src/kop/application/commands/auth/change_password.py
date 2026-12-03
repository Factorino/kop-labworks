from typing import override

from kop.application.dto.base import DTO
from kop.application.errors.auth import InvalidSessionError, WrongCurrentPasswordError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.auth.session_provider import ISessionProvider, Session
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.domain.entities.user import User
from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.password import PasswordHash, PlainPassword


class ChangePasswordRequest(DTO):
    current_password: str
    new_password: str


class ChangePassword(Interactor[ChangePasswordRequest, None]):
    def __init__(
        self,
        identity_provider: IIdentityProvider,
        user_repository: IUserRepository,
        password_hasher: IPasswordHasher,
        session_provider: ISessionProvider,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._idp: IIdentityProvider = identity_provider
        self._user_repo: IUserRepository = user_repository
        self._hasher: IPasswordHasher = password_hasher
        self._sessions: ISessionProvider = session_provider
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: ChangePasswordRequest) -> None:
        actor: User = await self._idp.get_current_user()
        session: Session = await self._idp.get_current_session()

        async with self._txm.transaction():
            user: User | None = await self._user_repo.find_by_id(actor.id, for_update=True)
            if user is None or not user.is_active:
                raise InvalidSessionError

            await self._verify_current(user, request.current_password)
            new_password = PlainPassword(value=request.new_password)
            new_hash: PasswordHash = await self._hasher.hash(new_password)

            await self._sessions.revoke_all(user.id, keep=session.id)
            user.change_password(new_hash)
            await self._user_repo.update(user)

    async def _verify_current(self, user: User, raw: str) -> None:
        try:
            current = PlainPassword(value=raw)
        except ValidationError:
            raise WrongCurrentPasswordError from None
        if not await self._hasher.verify(current, user.password_hash):
            raise WrongCurrentPasswordError
