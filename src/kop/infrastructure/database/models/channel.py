from datetime import datetime

from sqlalchemy import UUID, Boolean, DateTime, LargeBinary, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from kop.domain.entities.channel import ChannelDestination
from kop.domain.identifiers import ChannelId
from kop.infrastructure.database.models.base import BaseORM


class ChannelORM(BaseORM):
    __tablename__ = "channels"
    __entity__ = "Channel"

    __table_args__ = (UniqueConstraint("type", "destination"),)

    id: Mapped[ChannelId] = mapped_column(UUID(as_uuid=True), primary_key=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    destination: Mapped[ChannelDestination] = mapped_column(String(128), nullable=False)

    # Fernet token over the credentials JSON; only the credentials store touches it.
    credentials: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
