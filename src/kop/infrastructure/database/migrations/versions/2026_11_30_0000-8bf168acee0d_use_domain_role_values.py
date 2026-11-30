"""Use domain values for persisted staff roles.

Revision ID: 8bf168acee0d
Revises: e47bd7d7ab0c
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alembic import op


revision: str = "8bf168acee0d"
down_revision: str | None = "e47bd7d7ab0c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE users SET role = CASE role WHEN 2 THEN 1 WHEN 4 THEN 2 END")
    op.create_check_constraint(op.f("ck_users_staff_role"), "users", "role IN (1, 2)")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_staff_role"), "users", type_="check")
    op.execute("UPDATE users SET role = CASE role WHEN 1 THEN 2 WHEN 2 THEN 4 END")
