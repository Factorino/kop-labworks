from typing import TYPE_CHECKING, override

from kop.application.dto.base import DTO
from kop.application.dto.query.filter import Filter
from kop.application.dto.query.pagination import DEFAULT_PAGINATION, Page, Pagination
from kop.application.dto.query.sort import Sort
from kop.application.dto.views.post import PostSummaryView
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.post import IPostReader, PostFilterField, PostSortField
from kop.application.services.access import AccessService
from kop.domain.enums.permission import Permission


if TYPE_CHECKING:
    from kop.domain.entities.user import User


class ListPostsRequest(DTO):
    filter: Filter[PostFilterField] | None = None
    sort: Sort[PostSortField] | None = None
    pagination: Pagination = DEFAULT_PAGINATION


class ListPostsResponse(DTO):
    page: Page[PostSummaryView]


class ListPosts(Interactor[ListPostsRequest, ListPostsResponse]):
    def __init__(
        self, access: AccessService, identity_provider: IIdentityProvider, post_reader: IPostReader
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._post_reader: IPostReader = post_reader

    @override
    async def execute(self, request: ListPostsRequest) -> ListPostsResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.VIEW_DRAFTS)

        page: Page[PostSummaryView] = await self._post_reader.search(
            filter=request.filter,
            sort=request.sort,
            pagination=request.pagination,
        )
        return ListPostsResponse(page=page)
