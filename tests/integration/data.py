"""Domain fixtures shared by the PostgreSQL contract tests."""

from datetime import UTC, datetime
from typing import Final
from uuid import uuid4

from kop.domain.entities.channel import Channel, ChannelDestination
from kop.domain.entities.post import Post
from kop.domain.entities.user import User
from kop.domain.enums.user_role import UserRole
from kop.domain.identifiers import ChannelId, PostId, UserId
from kop.domain.value_objects.channel_type import ChannelType
from kop.domain.value_objects.content import ParagraphBlock, PostContent, TextSpan
from kop.domain.value_objects.password import PasswordHash
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug
from kop.domain.value_objects.username import Username


NOW: Final[datetime] = datetime(2026, 11, 30, tzinfo=UTC)


def make_user(name: str = "operator", role: UserRole = UserRole.ADMIN) -> User:
    return User(
        id=UserId(uuid4()),
        username=Username(value=name),
        password_hash=PasswordHash(b"test-password-hash"),
        role=role,
        created_at=NOW,
    )


def make_post(author_id: UserId, slug: str = "post") -> Post:
    return Post(
        id=PostId(uuid4()),
        author_id=author_id,
        updated_by=author_id,
        title=PostTitle(value=slug),
        slug=Slug(value=slug),
        content=PostContent(
            blocks=(ParagraphBlock(spans=(TextSpan(text="Blog entry", bold=True),)),)
        ),
        created_at=NOW,
        updated_at=NOW,
    )


def make_channel() -> Channel:
    return Channel(
        id=ChannelId(uuid4()),
        type=ChannelType(value="telegram"),
        title="Blog",
        destination=ChannelDestination("@test-blog"),
        created_at=NOW,
        updated_at=NOW,
    )
