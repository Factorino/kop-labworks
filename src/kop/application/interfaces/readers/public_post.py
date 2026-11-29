from abc import abstractmethod
from typing import Protocol

from kop.application.dto.query.cursor import (
    DEFAULT_CURSOR_PAGINATION,
    CursorPage,
    CursorPagination,
)
from kop.application.dto.views.post import PublicPostSummaryView, PublicPostView
from kop.domain.value_objects.slug import Slug


class IPublicPostReader(Protocol):
    """Read posts that are currently visible to the public."""

    @abstractmethod
    async def find_by_slug(self, slug: Slug) -> PublicPostView | None:
        """Return the published post at the slug if it is publicly visible."""

    @abstractmethod
    async def list_posts(
        self,
        pagination: CursorPagination = DEFAULT_CURSOR_PAGINATION,
    ) -> CursorPage[PublicPostSummaryView]:
        """List publicly visible posts using cursor pagination."""
