from datetime import datetime
from typing import Any

from sqlalchemy import UUID, DateTime, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kop.application.interfaces.messaging.outbox import OutboxMessageId, RoutingKey
from kop.infrastructure.database.models.base import BaseORM


class OutboxORM(BaseORM):
    __tablename__ = "outbox"
    __entity__ = "Outbox message"

    id: Mapped[OutboxMessageId] = mapped_column(UUID(as_uuid=True), primary_key=True)
    routing_key: Mapped[RoutingKey] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# Partial: dispatched rows, nearly the whole table, are not indexed.
Index(
    "ix_outbox_pending",
    OutboxORM.available_at,
    postgresql_where=text("dispatched_at IS NULL"),
)
