# --- PG: Public feed visibility and cursor pagination -----------------------

from __future__ import annotations

import base64
from typing import TYPE_CHECKING

import pytest
from tests.integration.data import NOW, make_post, make_user

from kop.application.dto.query.cursor import CursorPage, CursorPagination
from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.slug import Slug
from kop.infrastructure.database.readers.public_post import SAPublicPostReader
from kop.infrastructure.database.repositories.post import SAPostRepository
from kop.infrastructure.database.repositories.user import SAUserRepository


if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from kop.application.dto.views.post import PublicPostSummaryView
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
