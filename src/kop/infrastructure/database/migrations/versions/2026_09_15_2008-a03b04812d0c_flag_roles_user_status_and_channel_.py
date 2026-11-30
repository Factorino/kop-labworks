"""flag roles, user status and channel destination

Revision ID: a03b04812d0c
Revises: aed02f526230
Create Date: 2026-09-15 20:08:59.928104
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a03b04812d0c"
down_revision: str | None = "aed02f526230"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Role bit values of kop.domain.enums.user_role.UserRole at this revision.
_MODERATOR: int = 2
_ADMIN: int = 4


def upgrade() -> None:
    op.alter_column("channels", "external_id", new_column_name="destination")

    op.drop_constraint(op.f("ck_users_staff_role"), "users", type_="check")
    op.alter_column(
        "users",
        "role",
        existing_type=sa.String(length=16),
        type_=sa.Integer(),
        existing_nullable=False,
        postgresql_using=(
            f"CASE role WHEN 'admin' THEN {_ADMIN} WHEN 'moderator' THEN {_MODERATOR} END"
        ),
    )

    op.add_column("users", sa.Column("status", sa.String(length=16), nullable=True))
    op.execute("UPDATE users SET status = CASE WHEN is_active THEN 'active' ELSE 'blocked' END")
    op.alter_column("users", "status", nullable=False)
    op.create_check_constraint(
        op.f("ck_users_user_status"),
        "users",
        "status IN ('active', 'blocked')",
    )
    op.drop_column("users", "is_active")


def downgrade() -> None:
    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=True))
    op.execute("UPDATE users SET is_active = status = 'active'")
    op.alter_column("users", "is_active", nullable=False)
    op.drop_constraint(op.f("ck_users_user_status"), "users", type_="check")
    op.drop_column("users", "status")

    op.alter_column(
        "users",
        "role",
        existing_type=sa.Integer(),
        type_=sa.String(length=16),
        existing_nullable=False,
        postgresql_using=f"CASE WHEN role & {_ADMIN} > 0 THEN 'admin' ELSE 'moderator' END",
    )
    op.create_check_constraint(
        op.f("ck_users_staff_role"), "users", "role IN ('admin', 'moderator')"
    )

    op.alter_column("channels", "destination", new_column_name="external_id")
