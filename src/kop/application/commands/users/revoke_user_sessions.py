from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.errors.user import UserNotFoundError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import UserId


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class RevokeUserSessionsRequest(DTO):
    user_id: UserId


class RevokeUserSessions(Interactor[RevokeUserSessionsRequest, None]):
    def __init__(
        self,
        access: AccessService,
        identity_provider: IIdentityProvider,
        user_repository: IUserRepository,
        session_provider: ISessionProvider,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._user_repo: IUserRepository = user_repository
        self._sessions: ISessionProvider = session_provider

    @override
    async def execute(self, request: RevokeUserSessionsRequest) -> None:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_STAFF)

        if await self._user_repo.find_by_id(request.user_id) is None:
            raise UserNotFoundError(value=request.user_id)

        await self._sessions.revoke_all(request.user_id)
