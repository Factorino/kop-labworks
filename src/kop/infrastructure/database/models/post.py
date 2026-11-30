from datetime import datetime
from typing import Any

from sqlalchemy import UUID, DateTime, Enum, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kop.domain.enums.post_status import PostStatus
from kop.domain.identifiers import PostId, UserId
from kop.infrastructure.database.models.base import BaseORM
from kop.infrastructure.database.models.user import UserORM


class PostORM(BaseORM):
    __tablename__ = "posts"
    __entity__ = "Post"

    id: Mapped[PostId] = mapped_column(UUID(as_uuid=True), primary_key=True)

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False)

    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)

    excerpt: Mapped[str] = mapped_column(String(300), nullable=False)

    status: Mapped[PostStatus] = mapped_column(
        Enum(
            PostStatus,
            name="post_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda members: [member.value for member in members],
        ),
        nullable=False,
    )

    revision: Mapped[int] = mapped_column(Integer, nullable=False)

    author_id: Mapped[UserId] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(UserORM.id, ondelete="RESTRICT"),
        nullable=False,
    )
    updated_by: Mapped[UserId] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(UserORM.id, ondelete="RESTRICT"),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # lazy="raise": an unplanned access fails instead of querying per row.
    author: Mapped[UserORM] = relationship(foreign_keys=[author_id], lazy="raise")
    editor: Mapped[UserORM] = relationship(foreign_keys=[updated_by], lazy="raise")


# Partial unique index: a deleted post releases its slug.
Index(
    "uq_posts_slug_live",
    PostORM.slug,
    unique=True,
    postgresql_where=text("deleted_at IS NULL"),
)

# Same order and condition as the public feed query.
Index(
    "ix_posts_published_feed",
    PostORM.published_at.desc(),
    PostORM.id.desc(),
    postgresql_where=text("status = 'published' AND deleted_at IS NULL"),
)

Index("ix_posts_created_at", PostORM.created_at.desc())
