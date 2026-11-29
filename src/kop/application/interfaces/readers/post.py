from abc import abstractmethod
from enum import StrEnum
from typing import Protocol

from kop.application.dto.query.filter import Filter
from kop.application.dto.query.pagination import DEFAULT_PAGINATION, Page, Pagination
from kop.application.dto.query.sort import Sort
from kop.application.dto.views.post import PostSummaryView, PostView
from kop.domain.identifiers import PostId


class PostFilterField(StrEnum):
    """Fields supported by the post search filter."""

    TITLE = "title"
    SLUG = "slug"
    STATUS = "status"
    AUTHOR_ID = "author_id"
    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"
    PUBLISHED_AT = "published_at"


class PostSortField(StrEnum):
    """Fields supported by the post search ordering."""

    TITLE = "title"
    STATUS = "status"
    CREATED_AT = "created_at"
    UPDATED_AT = "updated_at"
    PUBLISHED_AT = "published_at"


class IPostReader(Protocol):
    """Load post views for staff queries."""

    @abstractmethod
    async def find_by_id(self, post_id: PostId) -> PostView | None:
        """Return the post view if it exists and has not been deleted."""

    @abstractmethod
    async def search(
        self,
        filter: Filter[PostFilterField] | None = None,
        sort: Sort[PostSortField] | None = None,
        pagination: Pagination = DEFAULT_PAGINATION,
    ) -> Page[PostSummaryView]:
        """Return a page of matching posts with a stable order across pages."""
