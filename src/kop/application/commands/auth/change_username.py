from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.views.user import CurrentUserView
from kop.application.errors.auth import InvalidSessionError
from kop.application.errors.user import UsernameAlreadyExistsError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.value_objects.username import Username


if TYPE_CHECKING:
    from kop.domain.enums.permission import Permission


class ChangeUsernameRequest(DTO):
    username: str


class ChangeUsernameResponse(DTO):
    user: CurrentUserView


class ChangeUsername(Interactor[ChangeUsernameRequest, ChangeUsernameResponse]):
    def __init__(
        self,
        identity_provider: IIdentityProvider,
        user_repository: IUserRepository,
        access: AccessService,
        transaction_manager: AbstractTransactionManager,
    ) -> None:
        self._idp: IIdentityProvider = identity_provider
        self._user_repo: IUserRepository = user_repository
        self._access: AccessService = access
        self._txm: AbstractTransactionManager = transaction_manager

    @override
    async def execute(self, request: ChangeUsernameRequest) -> ChangeUsernameResponse:
        actor: User = await self._idp.get_current_user()
        username = Username(value=request.username)

        async with self._txm.transaction():
            user: User | None = await self._user_repo.find_by_id(actor.id, for_update=True)
            if user is None or not user.is_active:
                raise InvalidSessionError

            if username == user.username:
                return self._build_response(user)

            if await self._user_repo.exists_by_username(username):
                raise UsernameAlreadyExistsError(username=str(username))

            user.change_username(username)
            await self._user_repo.update(user)

        return self._build_response(user)

    def _build_response(self, user: User) -> ChangeUsernameResponse:
        permissions: Permission = self._access.permissions_of(user)
        view: CurrentUserView = CurrentUserView.from_user(user, permissions)
        return ChangeUsernameResponse(user=view)
