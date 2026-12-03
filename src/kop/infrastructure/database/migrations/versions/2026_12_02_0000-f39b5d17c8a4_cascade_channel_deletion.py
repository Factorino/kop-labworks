"""Delete delivery targets with their channel.

Revision ID: f39b5d17c8a4
Revises: 8bf168acee0d
Create Date: 2026-12-02
"""

from collections.abc import Sequence

from alembic import op


revision: str = "f39b5d17c8a4"
down_revision: str | None = "8bf168acee0d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FOREIGN_KEY: str = "fk_post_targets_channel_id_channels_id"
_INDEX: str = "ix_post_targets_channel_id"


def upgrade() -> None:
    _replace_foreign_key(ondelete="CASCADE")
    op.create_index(op.f(_INDEX), "post_targets", ["channel_id"])


def downgrade() -> None:
    _replace_foreign_key(ondelete="RESTRICT")
    op.drop_index(op.f(_INDEX), table_name="post_targets")


def _replace_foreign_key(*, ondelete: str) -> None:
    op.drop_constraint(op.f(_FOREIGN_KEY), "post_targets", type_="foreignkey")
    op.create_foreign_key(
        op.f(_FOREIGN_KEY),
        "post_targets",
        "channels",
        ["channel_id"],
        ["id"],
        ondelete=ondelete,
    )
