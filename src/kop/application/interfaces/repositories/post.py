from abc import abstractmethod
from typing import Protocol

from kop.domain.entities.post import Post
from kop.domain.identifiers import PostId
from kop.domain.value_objects.slug import Slug


class IPostRepository(Protocol):
    """Persist post aggregates and check live slug uniqueness."""

    @abstractmethod
    async def find_by_id(self, post_id: PostId, *, for_update: bool = False) -> Post | None:
        """Include soft-deleted posts and hold the lock through commit or rollback if requested."""

    @abstractmethod
    async def exists_by_slug(self, slug: Slug, *, exclude: PostId | None = None) -> bool:
        """Check live posts. Storage enforces uniqueness when saving."""

    @abstractmethod
    async def add(self, post: Post) -> None:
        """Stage a new post in the current transaction."""

    @abstractmethod
    async def update(self, post: Post) -> None:
        """Stage changes to an existing post."""
