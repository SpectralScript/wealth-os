from datetime import datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import now_china
from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return now_china()


class NewsSource(Base):
    __tablename__ = "news_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    config: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    documents: Mapped[list["SourceDocument"]] = relationship(back_populates="source")


class SourceDocument(Base):
    __tablename__ = "source_documents"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_source_documents_external_id"),
        UniqueConstraint("source_id", "canonical_url", name="uq_source_documents_canonical_url"),
        UniqueConstraint("source_id", "content_hash", name="uq_source_documents_content_hash"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("news_sources.id"),
        index=True,
        nullable=False,
    )
    external_id: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    canonical_url: Mapped[str | None] = mapped_column(String(1000))
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    document_url: Mapped[str | None] = mapped_column(String(1000))
    raw_payload: Mapped[dict[str, object]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    source: Mapped[NewsSource] = relationship(back_populates="documents")
    article: Mapped["NewsArticle | None"] = relationship(
        back_populates="source_document",
        uselist=False,
        cascade="all, delete-orphan",
    )

    @property
    def content_excerpt(self) -> str | None:
        value = self.raw_payload.get("content")
        if not isinstance(value, str):
            return None
        normalized = " ".join(value.split())
        return normalized[:1000] or None


class NewsArticle(Base):
    __tablename__ = "news_articles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_document_id: Mapped[str] = mapped_column(
        ForeignKey("source_documents.id"),
        unique=True,
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    canonical_url: Mapped[str | None] = mapped_column(String(1000))
    content_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    importance: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    source_document: Mapped[SourceDocument] = relationship(back_populates="article")
    instrument_links: Mapped[list["NewsInstrumentLink"]] = relationship(
        back_populates="article",
        cascade="all, delete-orphan",
    )

    @property
    def source(self) -> NewsSource:
        return self.source_document.source


class NewsInstrumentLink(Base):
    __tablename__ = "news_instrument_links"
    __table_args__ = (
        UniqueConstraint(
            "article_id",
            "market",
            "symbol",
            name="uq_news_instrument_links_identity",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    article_id: Mapped[str] = mapped_column(
        ForeignKey("news_articles.id"),
        index=True,
        nullable=False,
    )
    market: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    article: Mapped[NewsArticle] = relationship(back_populates="instrument_links")
