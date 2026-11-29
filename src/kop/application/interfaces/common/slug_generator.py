from abc import abstractmethod
from typing import Protocol

from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


class ISlugGenerator(Protocol):
    """Derive valid post slugs from titles."""

    @abstractmethod
    def generate(self, title: PostTitle, *, suffix: int | None = None) -> Slug:
        """Generate a slug and reserve space for the optional numeric suffix."""
