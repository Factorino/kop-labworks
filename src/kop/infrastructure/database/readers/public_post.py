from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import ClassVar, Final, override

from adaptix import P, Provider
from adaptix.conversion import get_converter, link, link_function
from sqlalchemy import Select, select

from kop.application.dto.content import PostContentDTO
from kop.application.dto.query.cursor import (
    DEFAULT_CURSOR_PAGINATION,
    CursorPage,
    CursorPagination,
    KeysetSort,
)
from kop.application.dto.query.sort import SortDirection
from kop.application.dto.views.post import PublicPostSummaryView, PublicPostView
from kop.application.interfaces.readers.public_post import IPublicPostReader
from kop.domain.enums.post_status import PostStatus
from kop.domain.value_objects.slug import Slug
from kop.infrastructure.database.models.post import PostORM
from kop.infrastructure.database.readers.base import SAReader
from kop.infrastructure.database.readers.pagination import KeysetPaginator


class _FeedKey(StrEnum):
    PUBLISHED_AT = "published_at"


def _published_at(row: PostORM) -> datetime:
    if row.published_at is None:
        raise ValueError(f"published post {row.id} has no published_at")
    return row.published_at


_published_at_link: Final[Provider] = link_function(
    _published_at,
    P[PublicPostSummaryView].published_at | P[PublicPostView].published_at,
)
_to_summary: Final[Callable[[PostORM], PublicPostSummaryView]] = get_converter(
    PostORM,
    PublicPostSummaryView,
    recipe=[_published_at_link],
)
_to_view: Final[Callable[[PostORM], PublicPostView]] = get_converter(
    PostORM,
    PublicPostView,
    recipe=[
        _published_at_link,
        link(P[PostORM].content, P[PublicPostView].content, coercer=PostContentDTO.model_validate),
    ],
)


class SAPublicPostReader(SAReader[PostORM], IPublicPostReader):
    _model: type[PostORM] = PostORM

    _paginator: ClassVar[KeysetPaginator[_FeedKey]] = KeysetPaginator(
        KeysetSort[_FeedKey](field=_FeedKey.PUBLISHED_AT, direction=SortDirection.DESC),
        key=(PostORM.published_at, PostORM.id),
    )

    @override
    async def find_by_slug(self, slug: Slug) -> PublicPostView | None:
        row: PostORM | None = await self._find_row(PostORM.slug == slug.value)
        return None if row is None else _to_view(row)

    @override
    async def list_posts(
        self,
        pagination: CursorPagination = DEFAULT_CURSOR_PAGINATION,
    ) -> CursorPage[PublicPostSummaryView]:
        return await self._paginator.fetch(
            self._select(),
            pagination,
            execute=self._execute,
            to_view=_to_summary,
        )

    @override
    def _select(self) -> Select[tuple[PostORM]]:
        return select(PostORM).where(
            PostORM.status == PostStatus.PUBLISHED,
            PostORM.deleted_at.is_(None),
        )
