"""增加研究原文独立归档证据

Revision ID: 20260721_0083
Revises: 20260720_0082
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260721_0083"
down_revision: str | None = "20260720_0082"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_document_archives",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_document_id", sa.String(length=36), nullable=False),
        sa.Column("evidence_record_id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("storage_backend", sa.String(length=32), nullable=True),
        sa.Column("bucket", sa.String(length=160), nullable=True),
        sa.Column("object_key", sa.String(length=600), nullable=True),
        sa.Column("media_type", sa.String(length=120), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_source_document_archives_status",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_source_document_archives_attempt_count",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_record_id"],
            ["data_item_records.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["data_jobs.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_document_id"],
            ["source_documents.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id"),
        sa.UniqueConstraint("object_key"),
        sa.UniqueConstraint("evidence_record_id"),
    )
    op.create_index(
        "ix_source_document_archives_evidence_record_id",
        "source_document_archives",
        ["evidence_record_id"],
    )
    op.create_index(
        "ix_source_document_archives_job_id",
        "source_document_archives",
        ["job_id"],
    )
    op.create_index(
        "ix_source_document_archives_source_document_id",
        "source_document_archives",
        ["source_document_id"],
    )
    op.create_index(
        "ix_source_document_archives_status",
        "source_document_archives",
        ["status"],
    )
    op.create_index(
        "ix_source_document_archives_next_attempt_at",
        "source_document_archives",
        ["next_attempt_at"],
    )
    op.create_index(
        "ix_source_document_archives_sha256",
        "source_document_archives",
        ["sha256"],
    )


def downgrade() -> None:
    op.drop_table("source_document_archives")
