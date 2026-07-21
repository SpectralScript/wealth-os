from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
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
    archives: Mapped[list["SourceDocumentArchive"]] = relationship(
        back_populates="source_document",
        cascade="all, delete-orphan",
        order_by="SourceDocumentArchive.created_at",
    )

    @property
    def evidence_record_id(self) -> str | None:
        value = self.datahub_evidence.get("record_id")
        return value if isinstance(value, str) else None

    @property
    def evidence_data_item_code(self) -> str | None:
        value = self.datahub_evidence.get("data_item_code")
        return value if isinstance(value, str) else None

    @property
    def evidence_known_at(self) -> datetime | None:
        return evidence_datetime(self.datahub_evidence.get("known_at"))

    @property
    def evidence_ingested_at(self) -> datetime | None:
        return evidence_datetime(self.datahub_evidence.get("ingested_at"))

    @property
    def content_excerpt(self) -> str | None:
        value = self.raw_payload.get("content")
        if not isinstance(value, str):
            return None
        normalized = " ".join(value.split())
        return normalized[:1000] or None

    @property
    def datahub_evidence(self) -> dict[str, object]:
        value = self.raw_payload.get("datahub_evidence")
        return value if isinstance(value, dict) else {}

    @property
    def current_archive(self) -> "SourceDocumentArchive | None":
        record_id = self.evidence_record_id
        if record_id is None:
            return None
        return next(
            (
                archive
                for archive in reversed(self.archives)
                if archive.evidence_record_id == record_id
            ),
            None,
        )

    @property
    def archive_status(self) -> str | None:
        archive = self.current_archive
        return archive.status if archive is not None else None

    @property
    def archive_sha256(self) -> str | None:
        archive = self.current_archive
        return archive.sha256 if archive is not None else None

    @property
    def archive_media_type(self) -> str | None:
        archive = self.current_archive
        return archive.media_type if archive is not None else None

    @property
    def archive_size_bytes(self) -> int | None:
        archive = self.current_archive
        return archive.size_bytes if archive is not None else None

    @property
    def archive_fetched_at(self) -> datetime | None:
        archive = self.current_archive
        return archive.fetched_at if archive is not None else None

    @property
    def current_extraction(self) -> "SourceDocumentExtraction | None":
        archive = self.current_archive
        return archive.current_extraction if archive is not None else None

    @property
    def extraction_status(self) -> str | None:
        extraction = self.current_extraction
        return extraction.status if extraction is not None else None

    @property
    def extraction_excerpt(self) -> str | None:
        extraction = self.current_extraction
        if extraction is None or extraction.text_content is None:
            return None
        return extraction.text_content[:1000]

    @property
    def extraction_page_count(self) -> int | None:
        extraction = self.current_extraction
        return extraction.page_count if extraction is not None else None

    @property
    def extraction_char_count(self) -> int | None:
        extraction = self.current_extraction
        return extraction.char_count if extraction is not None else None

    @property
    def extraction_text_sha256(self) -> str | None:
        extraction = self.current_extraction
        return extraction.text_sha256 if extraction is not None else None

    @property
    def extraction_requires_ocr(self) -> bool | None:
        extraction = self.current_extraction
        return extraction.requires_ocr if extraction is not None else None

    @property
    def extraction_truncated(self) -> bool | None:
        extraction = self.current_extraction
        return extraction.truncated if extraction is not None else None

    @property
    def extraction_parser(self) -> str | None:
        extraction = self.current_extraction
        if extraction is None:
            return None
        return f"{extraction.parser_code}:{extraction.parser_version}"


class SourceDocumentArchive(Base):
    __tablename__ = "source_document_archives"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_source_document_archives_status",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_source_document_archives_attempt_count",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_document_id: Mapped[str] = mapped_column(
        ForeignKey("source_documents.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    evidence_record_id: Mapped[str] = mapped_column(
        ForeignKey("data_item_records.id", ondelete="RESTRICT"),
        unique=True,
        index=True,
        nullable=False,
    )
    job_id: Mapped[str] = mapped_column(
        ForeignKey("data_jobs.id", ondelete="RESTRICT"),
        unique=True,
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(40),
        index=True,
        nullable=False,
        default="queued",
    )
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    storage_backend: Mapped[str | None] = mapped_column(String(32))
    bucket: Mapped[str | None] = mapped_column(String(160))
    object_key: Mapped[str | None] = mapped_column(String(600), unique=True)
    media_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    source_document: Mapped[SourceDocument] = relationship(back_populates="archives")
    extractions: Mapped[list["SourceDocumentExtraction"]] = relationship(
        back_populates="archive",
        cascade="all, delete-orphan",
        order_by="SourceDocumentExtraction.created_at",
    )

    @property
    def current_extraction(self) -> "SourceDocumentExtraction | None":
        return self.extractions[-1] if self.extractions else None


class SourceDocumentExtraction(Base):
    __tablename__ = "source_document_extractions"
    __table_args__ = (
        UniqueConstraint(
            "archive_id",
            "parser_code",
            "parser_version",
            name="uq_source_document_extractions_parser",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_source_document_extractions_status",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="ck_source_document_extractions_attempt_count",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    archive_id: Mapped[str] = mapped_column(
        ForeignKey("source_document_archives.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_id: Mapped[str] = mapped_column(
        ForeignKey("data_jobs.id", ondelete="RESTRICT"),
        unique=True,
        index=True,
        nullable=False,
    )
    parser_code: Mapped[str] = mapped_column(String(80), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(40), index=True, nullable=False, default="queued")
    page_count: Mapped[int | None] = mapped_column(Integer)
    char_count: Mapped[int | None] = mapped_column(Integer)
    text_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    text_content: Mapped[str | None] = mapped_column(Text)
    truncated: Mapped[bool] = mapped_column(nullable=False, default=False)
    requires_ocr: Mapped[bool] = mapped_column(nullable=False, default=False)
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    archive: Mapped[SourceDocumentArchive] = relationship(back_populates="extractions")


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


def evidence_datetime(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
