"""product concern tags and price_checked_at

Revision ID: c2e5f9a3b7d1
Revises: b1d4e8f2a6c9
Create Date: 2026-12-20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c2e5f9a3b7d1"
down_revision: str | Sequence[str] | None = "b1d4e8f2a6c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "concern_tags",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            )
        )
        batch_op.add_column(
            sa.Column("price_checked_at", sa.String(length=32), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.drop_column("price_checked_at")
        batch_op.drop_column("concern_tags")
