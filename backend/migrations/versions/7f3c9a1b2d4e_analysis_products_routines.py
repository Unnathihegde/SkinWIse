"""analysis, products, recommendations, and routines

Revision ID: 7f3c9a1b2d4e
Revises: ca7753784c4b
Create Date: 2026-12-20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7f3c9a1b2d4e"
down_revision: str | Sequence[str] | None = "ca7753784c4b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_admin",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )

    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("brand", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("price", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("brand", "name", name="uq_products_brand_name"),
    )
    op.create_index("ix_products_category", "products", ["category"])

    op.create_table(
        "product_ingredients",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="CASCADE", name="fk_product_ingredients_product_id_products"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("normalized_name", sa.String(length=200), nullable=False),
        sa.UniqueConstraint(
            "product_id", "normalized_name", name="uq_product_ingredient_name"
        ),
    )
    op.create_index("ix_product_ingredients_product_id", "product_ingredients", ["product_id"])
    op.create_index(
        "ix_product_ingredients_normalized_name", "product_ingredients", ["normalized_name"]
    )

    op.create_table(
        "skin_analyses",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_skin_analyses_user_id_users"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="model_unavailable",
        ),
        sa.Column("model_version", sa.String(length=128), nullable=True),
        sa.Column("quality_warnings", sa.JSON(), nullable=False),
        sa.Column("limitation_notice", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_skin_analyses_user_id", "skin_analyses", ["user_id"])

    op.create_table(
        "analysis_images",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "analysis_id",
            sa.Integer(),
            sa.ForeignKey(
                "skin_analyses.id",
                ondelete="CASCADE",
                name="fk_analysis_images_analysis_id_skin_analyses",
            ),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_analysis_images_user_id_users"),
            nullable=False,
        ),
        sa.Column("stored_path", sa.String(length=1024), nullable=False),
        sa.Column(
            "content_type",
            sa.String(length=64),
            nullable=False,
            server_default="image/jpeg",
        ),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_analysis_images_analysis_id", "analysis_images", ["analysis_id"], unique=True
    )
    op.create_index("ix_analysis_images_user_id", "analysis_images", ["user_id"])

    op.create_table(
        "detected_concerns",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "analysis_id",
            sa.Integer(),
            sa.ForeignKey(
                "skin_analyses.id",
                ondelete="CASCADE",
                name="fk_detected_concerns_analysis_id_skin_analyses",
            ),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=128), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_detected_concerns_analysis_id", "detected_concerns", ["analysis_id"])

    op.create_table(
        "recommendations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_recommendations_user_id_users"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="CASCADE", name="fk_recommendations_product_id_products"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_recommendations_user_id", "recommendations", ["user_id"])
    op.create_index("ix_recommendations_product_id", "recommendations", ["product_id"])

    op.create_table(
        "skincare_routines",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="fk_skincare_routines_user_id_users"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("time_of_day", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_skincare_routines_user_id", "skincare_routines", ["user_id"])

    op.create_table(
        "routine_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "routine_id",
            sa.Integer(),
            sa.ForeignKey(
                "skincare_routines.id",
                ondelete="CASCADE",
                name="fk_routine_items_routine_id_skincare_routines",
            ),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="SET NULL", name="fk_routine_items_product_id_products"),
            nullable=True,
        ),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(length=500), nullable=True),
    )
    op.create_index("ix_routine_items_routine_id", "routine_items", ["routine_id"])
    op.create_index("ix_routine_items_product_id", "routine_items", ["product_id"])


def downgrade() -> None:
    op.drop_index("ix_routine_items_product_id", table_name="routine_items")
    op.drop_index("ix_routine_items_routine_id", table_name="routine_items")
    op.drop_table("routine_items")

    op.drop_index("ix_skincare_routines_user_id", table_name="skincare_routines")
    op.drop_table("skincare_routines")

    op.drop_index("ix_recommendations_product_id", table_name="recommendations")
    op.drop_index("ix_recommendations_user_id", table_name="recommendations")
    op.drop_table("recommendations")

    op.drop_index("ix_detected_concerns_analysis_id", table_name="detected_concerns")
    op.drop_table("detected_concerns")

    op.drop_index("ix_analysis_images_user_id", table_name="analysis_images")
    op.drop_index("ix_analysis_images_analysis_id", table_name="analysis_images")
    op.drop_table("analysis_images")

    op.drop_index("ix_skin_analyses_user_id", table_name="skin_analyses")
    op.drop_table("skin_analyses")

    op.drop_index("ix_product_ingredients_normalized_name", table_name="product_ingredients")
    op.drop_index("ix_product_ingredients_product_id", table_name="product_ingredients")
    op.drop_table("product_ingredients")

    op.drop_index("ix_products_category", table_name="products")
    op.drop_table("products")

    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("is_admin")
