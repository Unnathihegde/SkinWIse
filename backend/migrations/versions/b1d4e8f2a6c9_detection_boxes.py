"""detection boxes and detector metadata

Revision ID: b1d4e8f2a6c9
Revises: 7f3c9a1b2d4e
Create Date: 2026-12-20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b1d4e8f2a6c9"
down_revision: str | Sequence[str] | None = "7f3c9a1b2d4e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("skin_analyses", schema=None) as batch_op:
        batch_op.add_column(sa.Column("detector_info", sa.JSON(), nullable=True))

    with op.batch_alter_table("detected_concerns", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "kind",
                sa.String(length=16),
                nullable=False,
                server_default="classifier",
            )
        )
        batch_op.add_column(sa.Column("x", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("y", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("w", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("h", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("detected_concerns", schema=None) as batch_op:
        batch_op.drop_column("h")
        batch_op.drop_column("w")
        batch_op.drop_column("y")
        batch_op.drop_column("x")
        batch_op.drop_column("kind")

    with op.batch_alter_table("skin_analyses", schema=None) as batch_op:
        batch_op.drop_column("detector_info")
