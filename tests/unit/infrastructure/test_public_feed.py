# --- UNIT: Public feed pagination and cursor validation ---------------------

from datetime import UTC, datetime
from typing import TYPE_CHECKING
from unittest.mock import Mock, NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.dto.query.cursor import CursorPage, CursorPagination
from kop.domain.errors.common import ValidationError
from kop.domain.identifiers import PostId
from kop.infrastructure.database.models.post import PostORM
from kop.infrastructure.database.readers.public_post import SAPublicPostReader


if TYPE_CHECKING:
    from collections.abc import ValuesView

    from sqlalchemy import Select

    from kop.application.dto.views.post import PublicPostSummaryView


# UNIT-97
async def test_public_feed_cursor_preserves_order_and_has_an_explicit_end() -> None:
    published_at: datetime = datetime(2026, 11, 30, tzinfo=UTC)
    first: PostORM = PostORM(
        id=PostId(UUID(int=2)),
        slug="new",
        title="New",
        excerpt="First Between images",
        content={
            "blocks": [
                {"type": "image", "media_id": str(UUID(int=4)), "caption": "First"},
                {"type": "paragraph", "spans": [{"text": "Between images"}]},
                {"type": "image", "media_id": str(UUID(int=3)), "alt": "Second"},
            ]
        },
        published_at=published_at,
    )
    second: PostORM = PostORM(
        id=PostId(UUID(int=1)),
        slug="old",
        title="Old",
        excerpt="",
        content={"blocks": []},
        published_at=published_at,
    )
    session: NonCallableMagicMock = create_autospec(AsyncSession, instance=True)
    result: Mock = Mock()
    result.scalars.return_value.unique.return_value.all.side_effect = [[first, second], [second]]
    targets: Mock = Mock()
    targets.tuples.side_effect = [
        [
            ("new", "telegram", "First channel", "https://t.me/public_channel/20"),
            ("new", "telegram", "Second channel", "https://t.me/c/12345/20"),
        ],
        [],
    ]
    session.execute.side_effect = [result, targets, result, targets]
    reader: SAPublicPostReader = SAPublicPostReader(session)

    page: CursorPage[PublicPostSummaryView] = await reader.list_posts(CursorPagination(limit=1))
    assert [post.slug for post in page.data] == ["new"]
    assert [str(image.media_id) for image in page.data[0].images] == [
        str(UUID(int=4)),
        str(UUID(int=3)),
    ]
    assert page.data[0].images[0].caption == "First"
    assert page.data[0].images[1].alt == "Second"
    assert page.data[0].excerpt == "Between images"
    assert [channel.title for channel in page.data[0].published_channels] == [
        "First channel",
        "Second channel",
    ]
    assert [channel.external_url for channel in page.data[0].published_channels] == [
        "https://t.me/public_channel/20",
        None,
    ]
    assert page.next_cursor is not None

    continuation: CursorPage[PublicPostSummaryView] = await reader.list_posts(
        CursorPagination(cursor=page.next_cursor, limit=1)
    )
    assert [post.slug for post in continuation.data] == ["old"]
    assert continuation.data[0].published_channels == ()
    assert continuation.data[0].images == ()
    assert continuation.next_cursor is None

    query: Select[tuple[PostORM]] = session.execute.await_args_list[2].args[0]
    bindings: dict[str, object] | None = query.compile().params
    assert bindings is not None
    params: ValuesView[object] = bindings.values()
    assert first.id in params
    assert published_at in params


# UNIT-98
async def test_public_feed_rejects_malformed_cursor_before_querying_postgres() -> None:
    session: NonCallableMagicMock = create_autospec(AsyncSession, instance=True)
    reader: SAPublicPostReader = SAPublicPostReader(session)

    with pytest.raises(ValidationError, match="cursor"):
        await reader.list_posts(CursorPagination(cursor="invalid", limit=1))

    session.execute.assert_not_awaited()
