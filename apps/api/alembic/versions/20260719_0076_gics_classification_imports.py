"""增加 GICS 授权分类导入与来源证据

Revision ID: 20260719_0076
Revises: 20260719_0075
Create Date: 2026-07-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260719_0076"
down_revision: str | None = "20260719_0075"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "instrument_classifications",
        sa.Column("scheme_version", sa.String(length=40)),
    )
    op.add_column(
        "instrument_classifications",
        sa.Column("source_reference", sa.String(length=500)),
    )
    op.add_column(
        "instrument_classifications",
        sa.Column("source_record_id", sa.String(length=160)),
    )

    op.create_table(
        "gics_classification_imports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("imported_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("provider_code", sa.String(length=80), nullable=False),
        sa.Column("source_package", sa.String(length=40), nullable=False),
        sa.Column("scheme_version", sa.String(length=40), nullable=False),
        sa.Column("source_reference", sa.String(length=500), nullable=False),
        sa.Column("source_file_name", sa.String(length=255), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("delivery_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("resolved_instrument_count", sa.Integer(), nullable=False),
        sa.Column("inserted_record_count", sa.Integer(), nullable=False),
        sa.Column("reused_record_count", sa.Integer(), nullable=False),
        sa.Column("findings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["imported_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_package",
            "scheme_version",
            "file_hash",
            name="uq_gics_classification_imports_source",
        ),
    )
    for column in (
        "imported_by_user_id",
        "provider_code",
        "source_package",
        "scheme_version",
        "file_hash",
        "as_of",
        "status",
    ):
        op.create_index(
            op.f(f"ix_gics_classification_imports_{column}"),
            "gics_classification_imports",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in reversed(
        (
            "imported_by_user_id",
            "provider_code",
            "source_package",
            "scheme_version",
            "file_hash",
            "as_of",
            "status",
        )
    ):
        op.drop_index(
            op.f(f"ix_gics_classification_imports_{column}"),
            table_name="gics_classification_imports",
        )
    op.drop_table("gics_classification_imports")
    op.drop_column("instrument_classifications", "source_record_id")
    op.drop_column("instrument_classifications", "source_reference")
    op.drop_column("instrument_classifications", "scheme_version")
