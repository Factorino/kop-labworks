from datetime import datetime

from sqlalchemy import UUID, CheckConstraint, DateTime, Enum, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.identifiers import UserId
from kop.domain.value_objects.password import PasswordHash
from kop.infrastructure.database.models.base import BaseORM
from kop.infrastructure.database.models.types import FlagType


class UserORM(BaseORM):
    __tablename__ = "users"
    __entity__ = "User"

    __table_args__ = (
        CheckConstraint(
            f"role IN ({UserRole.MODERATOR.value}, {UserRole.ADMIN.value})",
            name="staff_role",
        ),
    )

    id: Mapped[UserId] = mapped_column(UUID(as_uuid=True), primary_key=True)
    username: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    password_hash: Mapped[PasswordHash] = mapped_column(LargeBinary, nullable=False)
    role: Mapped[UserRole] = mapped_column(FlagType(UserRole), nullable=False)
    status: Mapped[UserStatus] = mapped_column(
        Enum(
            UserStatus,
            name="user_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda members: [member.value for member in members],
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
