from collections.abc import Callable
from typing import TYPE_CHECKING, ClassVar, Final, override

from adaptix import P, Provider
from adaptix.conversion import allow_unlinked_optional, get_converter, link
from sqlalchemy import Select, select
from sqlalchemy.orm import joinedload

from kop.application.dto.content import PostContentDTO
from kop.application.dto.query.filter import Filter
from kop.application.dto.query.pagination import DEFAULT_PAGINATION, Page, Pagination
from kop.application.dto.query.sort import Sort, SortDirection, SortParam
from kop.application.dto.views.post import PostSummaryView, PostView
from kop.application.interfaces.readers.post import IPostReader, PostFilterField, PostSortField
from kop.domain.identifiers import PostId
from kop.infrastructure.database.models.post import PostORM
from kop.infrastructure.database.readers.base import SAReader
from kop.infrastructure.database.readers.delivery import read_post_deliveries
from kop.infrastructure.database.readers.filtering import FilterPredicates
from kop.infrastructure.database.readers.pagination import OffsetPaginator
from kop.infrastructure.database.readers.sorting import QuerySort


if TYPE_CHECKING:
    from kop.application.dto.views.delivery import DeliveryView


_DEFAULT_SORT: Final[Sort[PostSortField]] = Sort[PostSortField](
    params=(
        SortParam[PostSortField](field=PostSortField.CREATED_AT, direction=SortDirection.DESC),
    ),
)
_editor_link: Final[Provider] = link(
    P[PostORM].editor,
    P[PostSummaryView].updated_by | P[PostView].updated_by,
)
_to_summary: Final[Callable[[PostORM], PostSummaryView]] = get_converter(
    PostORM,
    PostSummaryView,
    recipe=[_editor_link, allow_unlinked_optional(P[PostSummaryView].deliveries)],
)
_to_view: Final[Callable[[PostORM], PostView]] = get_converter(
    PostORM,
    PostView,
    recipe=[
        _editor_link,
        allow_unlinked_optional(P[PostView].deliveries),
        link(P[PostORM].content, P[PostView].content, coercer=PostContentDTO.model_validate),
    ],
)


class SAPostReader(SAReader[PostORM], IPostReader):
    _model: type[PostORM] = PostORM

    _filters: ClassVar[FilterPredicates[PostFilterField]] = FilterPredicates(
        {
            PostFilterField.TITLE: PostORM.title,
            PostFilterField.SLUG: PostORM.slug,
            PostFilterField.STATUS: PostORM.status,
            PostFilterField.AUTHOR_ID: PostORM.author_id,
            PostFilterField.CREATED_AT: PostORM.created_at,
            PostFilterField.UPDATED_AT: PostORM.updated_at,
            PostFilterField.PUBLISHED_AT: PostORM.published_at,
        },
    )

    _sorting: ClassVar[QuerySort[PostSortField]] = QuerySort(
        {
            PostSortField.TITLE: PostORM.title,
            PostSortField.STATUS: PostORM.status,
            PostSortField.CREATED_AT: PostORM.created_at,
            PostSortField.UPDATED_AT: PostORM.updated_at,
            PostSortField.PUBLISHED_AT: PostORM.published_at,
        },
        tie_break=(PostORM.id,),
    )

    @override
    async def find_by_id(self, post_id: PostId) -> PostView | None:
        row: PostORM | None = await self._find_row(PostORM.id == post_id)
        if row is None:
            return None

        deliveries: dict[PostId, tuple[DeliveryView, ...]] = await read_post_deliveries(
            self._execute, (post_id,)
        )
        return _to_view(row).model_copy(update={"deliveries": deliveries.get(post_id, ())})

    @override
    async def search(
        self,
        filter: Filter[PostFilterField] | None = None,
        sort: Sort[PostSortField] | None = None,
        pagination: Pagination = DEFAULT_PAGINATION,
    ) -> Page[PostSummaryView]:
        if sort is None or not sort.params:
            sort = _DEFAULT_SORT
        query: Select[tuple[PostORM]] = self._select().where(*self._filters.build(filter))
        query = query.order_by(*self._sorting.build(sort))
        listed: Page[PostSummaryView] = await OffsetPaginator.fetch(
            query, pagination, execute=self._execute, to_view=_to_summary
        )
        deliveries: dict[PostId, tuple[DeliveryView, ...]] = await read_post_deliveries(
            self._execute, tuple(post.id for post in listed.data)
        )
        enriched: tuple[PostSummaryView, ...] = tuple(
            post.model_copy(update={"deliveries": deliveries.get(post.id, ())})
            for post in listed.data
        )
        return listed.model_copy(update={"data": enriched})

    @override
    def _select(self) -> Select[tuple[PostORM]]:
        return (
            select(PostORM)
            .where(PostORM.deleted_at.is_(None))
            .options(joinedload(PostORM.author), joinedload(PostORM.editor))
        )
