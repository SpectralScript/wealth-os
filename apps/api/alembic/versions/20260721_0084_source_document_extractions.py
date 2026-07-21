"""增加研究 PDF 文本提取证据

Revision ID: 20260721_0084
Revises: 20260721_0083
Create Date: 2026-07-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260721_0084"
down_revision: str | None = "20260721_0083"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "source_document_extractions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("archive_id", sa.String(length=36), nullable=False),
        sa.Column("job_id", sa.String(length=36), nullable=False),
        sa.Column("parser_code", sa.String(length=80), nullable=False),
        sa.Column("parser_version", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("char_count", sa.Integer(), nullable=True),
        sa.Column("text_sha256", sa.String(length=64), nullable=True),
        sa.Column("text_content", sa.Text(), nullable=True),
        sa.Column("truncated", sa.Boolean(), nullable=False),
        sa.Column("requires_ocr", sa.Boolean(), nullable=False),
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_source_document_extractions_status",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_source_document_extractions_attempt_count",
        ),
        sa.ForeignKeyConstraint(
            ["archive_id"], ["source_document_archives.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["job_id"], ["data_jobs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "archive_id",
            "parser_code",
            "parser_version",
            name="uq_source_document_extractions_parser",
        ),
        sa.UniqueConstraint("job_id"),
    )
    for column in ("archive_id", "job_id", "status", "text_sha256", "next_attempt_at"):
        op.create_index(
            f"ix_source_document_extractions_{column}",
            "source_document_extractions",
            [column],
        )


def downgrade() -> None:
    op.drop_table("source_document_extractions")
