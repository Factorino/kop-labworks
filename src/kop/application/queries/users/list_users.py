from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.query.filter import Filter
from kop.application.dto.query.pagination import DEFAULT_PAGINATION, Page, Pagination
from kop.application.dto.query.sort import Sort
from kop.application.dto.views.user import UserView
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.user import IUserReader, UserFilterField, UserSortField
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class ListUsersRequest(DTO):
    filter: Filter[UserFilterField] | None = None
    sort: Sort[UserSortField] | None = None
    pagination: Pagination = DEFAULT_PAGINATION


class ListUsersResponse(DTO):
    page: Page[UserView]


class ListUsers(Interactor[ListUsersRequest, ListUsersResponse]):
    def __init__(
        self, access: AccessService, identity_provider: IIdentityProvider, user_reader: IUserReader
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._user_reader: IUserReader = user_reader

    @override
    async def execute(self, request: ListUsersRequest) -> ListUsersResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_STAFF)

        page: Page[UserView] = await self._user_reader.search(
            filter=request.filter,
            sort=request.sort,
            pagination=request.pagination,
        )
        return ListUsersResponse(page=page)
