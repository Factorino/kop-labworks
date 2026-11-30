from datetime import datetime

from sqlalchemy import UUID, DateTime, Enum, ForeignKey, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from kop.domain.entities.media_asset import StorageKey
from kop.domain.enums.image_format import ImageFormat
from kop.domain.identifiers import MediaId, UserId
from kop.infrastructure.database.models.base import BaseORM
from kop.infrastructure.database.models.user import UserORM


class MediaAssetORM(BaseORM):
    __tablename__ = "media_assets"
    __entity__ = "Media"

    id: Mapped[MediaId] = mapped_column(UUID(as_uuid=True), primary_key=True)

    storage_key: Mapped[StorageKey] = mapped_column(String(255), nullable=False, unique=True)

    format: Mapped[ImageFormat] = mapped_column(
        Enum(
            ImageFormat,
            name="image_format",
            native_enum=False,
            create_constraint=True,
            length=8,
            values_callable=lambda members: [member.value for member in members],
        ),
        nullable=False,
    )

    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)

    checksum: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)

    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)

    uploaded_by: Mapped[UserId] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(UserORM.id, ondelete="RESTRICT"),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
