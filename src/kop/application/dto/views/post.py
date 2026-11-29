from datetime import datetime

from kop.application.dto.base import DTO
from kop.application.dto.content import PostContentDTO
from kop.domain.enums.post_status import PostStatus
from kop.domain.identifiers import PostId, UserId


class PostAuthorView(DTO):
    id: UserId
    username: str


class PostSummaryView(DTO):
    id: PostId
    title: str
    slug: str
    excerpt: str
    status: PostStatus
    revision: int
    author: PostAuthorView
    updated_by: PostAuthorView
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None


class PostView(PostSummaryView):
    content: PostContentDTO


class PublicPostSummaryView(DTO):
    slug: str
    title: str
    excerpt: str
    published_at: datetime


class PublicPostView(PublicPostSummaryView):
    content: PostContentDTO
    updated_at: datetime
