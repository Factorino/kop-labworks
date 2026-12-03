from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar, Final, override
from urllib.parse import SplitResult, urlsplit

from adaptix import P, Provider
from adaptix.conversion import allow_unlinked_optional, get_converter, link, link_function
from sqlalchemy import Result, Select, select

from kop.application.dto.content import ImageBlockDTO, PostContentDTO
from kop.application.dto.query.cursor import (
    DEFAULT_CURSOR_PAGINATION,
    CursorPage,
    CursorPagination,
    KeysetSort,
)
from kop.application.dto.query.sort import SortDirection
from kop.application.dto.views.post import (
    PublicPostChannelView,
    PublicPostSummaryView,
    PublicPostView,
)
from kop.application.interfaces.readers.public_post import IPublicPostReader
from kop.domain.enums.delivery import DesiredPresence
from kop.domain.enums.post_status import PostStatus
from kop.domain.value_objects.slug import Slug
from kop.infrastructure.database.models.channel import ChannelORM
from kop.infrastructure.database.models.post import PostORM
from kop.infrastructure.database.models.post_target import PostTargetORM
from kop.infrastructure.database.readers.base import SAReader
from kop.infrastructure.database.readers.pagination import KeysetPaginator


class _FeedKey(StrEnum):
    PUBLISHED_AT = "published_at"


def _published_at(row: PostORM) -> datetime:
    if row.published_at is None:
        raise ValueError(f"published post {row.id} has no published_at")
    return row.published_at


def _images(content: dict[str, Any]) -> tuple[ImageBlockDTO, ...]:
    return tuple(
        ImageBlockDTO.model_validate(block)
        for block in content.get("blocks", ())
        if block["type"] == "image"
    )


def _feed_excerpt(row: PostORM) -> str:
    blocks: Sequence[dict[str, Any]] = row.content.get("blocks", ())
    body: list[dict[str, Any]] = [block for block in blocks if block["type"] != "image"]
    if len(body) == len(blocks):
        return row.excerpt
    return PostContentDTO.model_validate({"blocks": body}).to_domain().excerpt


_published_at_link: Final[Provider] = link_function(
    _published_at,
    P[PublicPostSummaryView].published_at | P[PublicPostView].published_at,
)
_to_summary: Final[Callable[[PostORM], PublicPostSummaryView]] = get_converter(
    PostORM,
    PublicPostSummaryView,
    recipe=[
        _published_at_link,
        allow_unlinked_optional(P[PublicPostSummaryView].published_channels),
        link(P[PostORM].content, P[PublicPostSummaryView].images, coercer=_images),
        link_function(_feed_excerpt, P[PublicPostSummaryView].excerpt),
    ],
)
_to_view: Final[Callable[[PostORM], PublicPostView]] = get_converter(
    PostORM,
    PublicPostView,
    recipe=[
        _published_at_link,
        allow_unlinked_optional(P[PublicPostView].published_channels),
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
        if row is None:
            return None

        channels: dict[str, tuple[PublicPostChannelView, ...]] = await self._channels_by_slug(
            (row.slug,)
        )
        return _to_view(row).model_copy(update={"published_channels": channels.get(row.slug, ())})

    @override
    async def list_posts(
        self,
        pagination: CursorPagination = DEFAULT_CURSOR_PAGINATION,
    ) -> CursorPage[PublicPostSummaryView]:
        page: CursorPage[PublicPostSummaryView] = await self._paginator.fetch(
            self._select(),
            pagination,
            execute=self._execute,
            to_view=_to_summary,
        )
        channels: dict[str, tuple[PublicPostChannelView, ...]] = await self._channels_by_slug(
            tuple(post.slug for post in page.data)
        )
        enriched: tuple[PublicPostSummaryView, ...] = tuple(
            post.model_copy(update={"published_channels": channels.get(post.slug, ())})
            for post in page.data
        )
        return page.model_copy(update={"data": enriched})

    @override
    def _select(self) -> Select[tuple[PostORM]]:
        return select(PostORM).where(
            PostORM.status == PostStatus.PUBLISHED,
            PostORM.deleted_at.is_(None),
        )

    async def _channels_by_slug(
        self, slugs: Sequence[str]
    ) -> dict[str, tuple[PublicPostChannelView, ...]]:
        if not slugs:
            return {}

        query: Select[tuple[str, str, str, str | None]] = (
            self._select()
            .with_only_columns(
                PostORM.slug, ChannelORM.type, ChannelORM.title, PostTargetORM.external_url
            )
            .join(PostTargetORM, PostTargetORM.post_id == PostORM.id)
            .join(ChannelORM, ChannelORM.id == PostTargetORM.channel_id)
            .where(
                PostORM.slug.in_(slugs),
                PostTargetORM.selected.is_(True),
                PostTargetORM.desired == DesiredPresence.PRESENT,
                PostTargetORM.external_id.is_not(None),
            )
            .order_by(ChannelORM.type, ChannelORM.title, ChannelORM.id)
        )
        result: Result[tuple[str, str, str, str | None]] = await self._execute(query)
        grouped: defaultdict[str, list[PublicPostChannelView]] = defaultdict(list)
        for slug, platform, title, external_url in result.tuples():
            channel = PublicPostChannelView(
                type=platform, title=title, external_url=_public_url(external_url)
            )
            grouped[slug].append(channel)

        return {slug: tuple(channels) for slug, channels in grouped.items()}


def _public_url(url: str | None) -> str | None:
    if not url:
        return None

    try:
        parts: SplitResult = urlsplit(url)
        if parts.scheme not in {"https", "http"} or parts.hostname is None:
            return None
    except ValueError:
        return None

    if parts.hostname == "t.me" and parts.path.startswith("/c/"):
        return None

    return url
