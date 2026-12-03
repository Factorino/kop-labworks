# --- PG: Public feed visibility and cursor pagination -----------------------

from __future__ import annotations

import base64
from dataclasses import replace
from typing import TYPE_CHECKING
from uuid import uuid4

import pytest
from tests.integration.data import NOW, make_channel, make_post, make_user

from kop.application.dto.query.cursor import CursorPage, CursorPagination
from kop.application.dto.views.post import PublicPostChannelView
from kop.domain.entities.channel import ChannelDestination
from kop.domain.entities.post_target import ExternalPostRef, PostTarget
from kop.domain.enums.delivery import DesiredPresence, SyncState
from kop.domain.errors.common import ValidationError
from kop.domain.identifiers import PostTargetId
from kop.domain.value_objects.slug import Slug
from kop.infrastructure.database.readers.public_post import SAPublicPostReader
from kop.infrastructure.database.repositories.channel import SAChannelRepository
from kop.infrastructure.database.repositories.post import SAPostRepository
from kop.infrastructure.database.repositories.post_target import SAPostTargetRepository
from kop.infrastructure.database.repositories.user import SAUserRepository


if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from kop.application.dto.views.post import PublicPostSummaryView, PublicPostView
    from kop.domain.entities.channel import Channel
    from kop.domain.entities.post import Post
    from kop.domain.entities.user import User


# PG-05
async def test_feed_paginates_tied_dates_and_hides_non_public_posts(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        user: User = make_user()
        await SAUserRepository(session).add(user)
        await session.flush()
        public: list[Post] = [make_post(user.id, f"public-{index}") for index in range(5)]
        draft: Post
        unpublished: Post
        deleted: Post
        draft, unpublished, deleted = (
            make_post(user.id, status) for status in ("draft", "unpublished", "deleted")
        )
        for post in [*public, unpublished, deleted]:
            post.publish(editor=user.id, now=NOW)
        unpublished.unpublish(editor=user.id, now=NOW)
        deleted.delete(editor=user.id, now=NOW)

        for post in [*public, draft, unpublished, deleted]:
            await SAPostRepository(session).add(post)
        await session.commit()

    async with sessions() as session:
        reader: SAPublicPostReader = SAPublicPostReader(session)
        cursor: str | None = None
        actual: list[str] = []
        for expected_size in [2, 2, 1]:
            page: CursorPage[PublicPostSummaryView] = await reader.list_posts(
                CursorPagination(cursor=cursor, limit=2)
            )
            assert len(page.data) == expected_size
            assert all(post.published_at == NOW for post in page.data)
            actual.extend(post.slug for post in page.data)
            cursor = page.next_cursor
            assert page.has_next is (expected_size == 2)

        assert cursor is None
        assert actual == [
            post.slug.value for post in sorted(public, key=lambda p: p.id, reverse=True)
        ]

        for slug in ("draft", "unpublished", "deleted"):
            assert await reader.find_by_slug(Slug(value=slug)) is None


# PG-07
@pytest.mark.parametrize(
    "cursor",
    [
        pytest.param("%%%broken%%%", id="malformed"),
        pytest.param(
            base64.urlsafe_b64encode(b'{"v":1,"f":"published_at","d":"asc","k":[0,0]}').decode(),
            id="different-sort-order",
        ),
        pytest.param(
            base64.urlsafe_b64encode(
                b'{"v":1,"f":"published_at","d":"desc","k":[0,"bad-id"]}'
            ).decode(),
            id="invalid-key-values",
        ),
    ],
)
async def test_feed_rejects_bad_cursors(
    sessions: async_sessionmaker[AsyncSession],
    cursor: str,
) -> None:
    async with sessions() as session:
        with pytest.raises(ValidationError):
            await SAPublicPostReader(session).list_posts(CursorPagination(cursor=cursor))


# PG-11
async def test_public_readers_only_show_selected_published_copies_of_each_post(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    user: User = make_user()
    post: Post = make_post(user.id, "with-deliveries")
    other: Post = make_post(user.id, "without-deliveries")
    public_channel: Channel = make_channel()
    public_url: str = "https://t.me/public_channel/20"
    published: PostTarget = PostTarget(
        id=PostTargetId(uuid4()),
        post_id=post.id,
        channel_id=public_channel.id,
        desired=DesiredPresence.PRESENT,
        sync_state=SyncState.NEEDS_REVIEW,
        external_id=ExternalPostRef("20"),
        external_url=public_url,
        external_meta={},
        updated_at=NOW,
    )
    variants: dict[str, PostTarget] = {
        "Deselected": replace(published, selected=False),
        "Pending removal": replace(published, desired=DesiredPresence.ABSENT),
        "Pending publication": replace(published, external_id=None),
        "Private": replace(published, external_url="https://t.me/c/12345/20"),
        "Unsafe": replace(published, external_url="javascript:alert(1)"),
    }

    async with sessions() as session:
        await SAUserRepository(session).add(user)
        await session.flush()
        posts: SAPostRepository = SAPostRepository(session)
        channels: SAChannelRepository = SAChannelRepository(session)
        targets: SAPostTargetRepository = SAPostTargetRepository(session)
        for entry in (post, other):
            entry.publish(editor=user.id, now=NOW)
            await posts.add(entry)
        await channels.add(public_channel)
        await session.flush()
        await targets.add(published)

        for index, (title, variant) in enumerate(variants.items()):
            channel: Channel = replace(
                make_channel(), title=title, destination=ChannelDestination(f"@channel_{index}")
            )
            await channels.add(channel)
            await session.flush()
            await targets.add(replace(variant, id=PostTargetId(uuid4()), channel_id=channel.id))
        await session.commit()

        reader: SAPublicPostReader = SAPublicPostReader(session)
        page: CursorPage[PublicPostSummaryView] = await reader.list_posts()
        detail: PublicPostView | None = await reader.find_by_slug(post.slug)

        expected: tuple[PublicPostChannelView, ...] = (
            PublicPostChannelView(type="telegram", title="Blog", external_url=public_url),
            PublicPostChannelView(type="telegram", title="Private"),
            PublicPostChannelView(type="telegram", title="Unsafe"),
        )
        assert {entry.slug: entry.published_channels for entry in page.data} == {
            post.slug.value: expected,
            other.slug.value: (),
        }
        assert detail is not None
        assert detail.published_channels == expected
