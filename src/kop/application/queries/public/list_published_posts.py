from typing import override

from kop.application.dto.base import DTO
from kop.application.dto.query.cursor import (
    DEFAULT_CURSOR_PAGINATION,
    CursorPage,
    CursorPagination,
)
from kop.application.dto.views.post import PublicPostSummaryView
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.readers.public_post import IPublicPostReader


class ListPublishedPostsRequest(DTO):
    pagination: CursorPagination = DEFAULT_CURSOR_PAGINATION


class ListPublishedPostsResponse(DTO):
    page: CursorPage[PublicPostSummaryView]


class ListPublishedPosts(Interactor[ListPublishedPostsRequest, ListPublishedPostsResponse]):
    def __init__(self, post_reader: IPublicPostReader) -> None:
        self._post_reader: IPublicPostReader = post_reader

    @override
    async def execute(self, request: ListPublishedPostsRequest) -> ListPublishedPostsResponse:
        page: CursorPage[PublicPostSummaryView] = await self._post_reader.list_posts(
            request.pagination,
        )
        return ListPublishedPostsResponse(page=page)
