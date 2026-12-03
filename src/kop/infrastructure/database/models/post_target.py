from datetime import datetime
from typing import Any

from sqlalchemy import (
    UUID,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from kop.domain.entities.post_target import ExternalPostRef
from kop.domain.enums.delivery import DesiredPresence, SyncState
from kop.domain.identifiers import ChannelId, PostId, PostTargetId
from kop.infrastructure.database.models.base import BaseORM
from kop.infrastructure.database.models.channel import ChannelORM
from kop.infrastructure.database.models.post import PostORM


def _text_enum(enum: type[Any], name: str) -> Enum:
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=16,
        values_callable=lambda members: [member.value for member in members],
    )


class PostTargetORM(BaseORM):
    __tablename__ = "post_targets"
    __entity__ = "Delivery"

    __table_args__ = (UniqueConstraint("post_id", "channel_id"),)

    id: Mapped[PostTargetId] = mapped_column(UUID(as_uuid=True), primary_key=True)
    post_id: Mapped[PostId] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(PostORM.id, ondelete="CASCADE"),
        nullable=False,
    )
    channel_id: Mapped[ChannelId] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(ChannelORM.id, ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    selected: Mapped[bool] = mapped_column(Boolean, nullable=False)
    desired: Mapped[DesiredPresence] = mapped_column(
        _text_enum(DesiredPresence, "desired_presence"),
        nullable=False,
    )
    desired_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    sync_state: Mapped[SyncState] = mapped_column(
        _text_enum(SyncState, "sync_state"),
        nullable=False,
    )

    external_id: Mapped[ExternalPostRef | None] = mapped_column(String(128), nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    external_meta: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    published_revision: Mapped[int | None] = mapped_column(Integer, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    in_flight_since: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    channel: Mapped[ChannelORM] = relationship(lazy="raise")


Index(
    "ix_post_targets_in_flight",
    PostTargetORM.in_flight_since,
    postgresql_where=text("sync_state = 'in_flight'"),
)
