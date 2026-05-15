"""新闻公告雷达

Revision ID: 20260515_0005
Revises: 20260515_0004
Create Date: 2026-05-15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260515_0005"
down_revision: str | None = "20260515_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "news_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_news_sources_code"), "news_sources", ["code"], unique=True)
    op.create_index(op.f("ix_news_sources_source_type"), "news_sources", ["source_type"])

    op.create_table(
        "source_documents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_id", sa.String(length=36), nullable=False),
        sa.Column("external_id", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("canonical_url", sa.String(length=1000), nullable=True),
        sa.Column("content_hash", sa.String(length=128), nullable=False),
        sa.Column("document_url", sa.String(length=1000), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["news_sources.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_id", "canonical_url", name="uq_source_documents_canonical_url"),
        sa.UniqueConstraint("source_id", "content_hash", name="uq_source_documents_content_hash"),
        sa.UniqueConstraint("source_id", "external_id", name="uq_source_documents_external_id"),
    )
    op.create_index(
        op.f("ix_source_documents_published_at"),
        "source_documents",
        ["published_at"],
    )
    op.create_index(op.f("ix_source_documents_source_id"), "source_documents", ["source_id"])

    op.create_table(
        "news_articles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_document_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("canonical_url", sa.String(length=1000), nullable=True),
        sa.Column("content_hash", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("importance", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_document_id"], ["source_documents.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_news_articles_event_type"), "news_articles", ["event_type"])
    op.create_index(op.f("ix_news_articles_importance"), "news_articles", ["importance"])
    op.create_index(op.f("ix_news_articles_published_at"), "news_articles", ["published_at"])
    op.create_index(
        op.f("ix_news_articles_source_document_id"),
        "news_articles",
        ["source_document_id"],
        unique=True,
    )

    op.create_table(
        "news_instrument_links",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("article_id", sa.String(length=36), nullable=False),
        sa.Column("market", sa.String(length=16), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["article_id"], ["news_articles.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "article_id",
            "market",
            "symbol",
            name="uq_news_instrument_links_identity",
        ),
    )
    op.create_index(
        op.f("ix_news_instrument_links_article_id"),
        "news_instrument_links",
        ["article_id"],
    )
    op.create_index(op.f("ix_news_instrument_links_market"), "news_instrument_links", ["market"])
    op.create_index(op.f("ix_news_instrument_links_symbol"), "news_instrument_links", ["symbol"])


def downgrade() -> None:
    op.drop_index(op.f("ix_news_instrument_links_symbol"), table_name="news_instrument_links")
    op.drop_index(op.f("ix_news_instrument_links_market"), table_name="news_instrument_links")
    op.drop_index(
        op.f("ix_news_instrument_links_article_id"),
        table_name="news_instrument_links",
    )
    op.drop_table("news_instrument_links")
    op.drop_index(op.f("ix_news_articles_source_document_id"), table_name="news_articles")
    op.drop_index(op.f("ix_news_articles_published_at"), table_name="news_articles")
    op.drop_index(op.f("ix_news_articles_importance"), table_name="news_articles")
    op.drop_index(op.f("ix_news_articles_event_type"), table_name="news_articles")
    op.drop_table("news_articles")
    op.drop_index(op.f("ix_source_documents_source_id"), table_name="source_documents")
    op.drop_index(op.f("ix_source_documents_published_at"), table_name="source_documents")
    op.drop_table("source_documents")
    op.drop_index(op.f("ix_news_sources_source_type"), table_name="news_sources")
    op.drop_index(op.f("ix_news_sources_code"), table_name="news_sources")
    op.drop_table("news_sources")
