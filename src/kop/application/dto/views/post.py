from datetime import datetime

from kop.application.dto.base import DTO
from kop.application.dto.content import ImageBlockDTO, PostContentDTO
from kop.application.dto.views.delivery import DeliveryView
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
    deliveries: tuple[DeliveryView, ...] = ()


class PostView(PostSummaryView):
    content: PostContentDTO


class PublicPostChannelView(DTO):
    type: str
    title: str
    external_url: str | None = None


class PublicPostHeaderView(DTO):
    slug: str
    title: str
    excerpt: str
    published_at: datetime
    published_channels: tuple[PublicPostChannelView, ...] = ()


class PublicPostSummaryView(PublicPostHeaderView):
    images: tuple[ImageBlockDTO, ...] = ()


class PublicPostView(PublicPostHeaderView):
    content: PostContentDTO
    updated_at: datetime
