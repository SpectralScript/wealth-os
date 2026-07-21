from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NewsSourceRead(BaseModel):
    id: str
    code: str
    name: str
    source_type: str

    model_config = ConfigDict(from_attributes=True)


class SourceDocumentRead(BaseModel):
    id: str
    external_id: str
    title: str
    published_at: datetime
    canonical_url: str | None
    content_hash: str
    document_url: str | None
    evidence_record_id: str | None = None
    evidence_data_item_code: str | None = None
    evidence_known_at: datetime | None = None
    evidence_ingested_at: datetime | None = None
    content_excerpt: str | None = None
    archive_status: str | None = None
    archive_sha256: str | None = None
    archive_media_type: str | None = None
    archive_size_bytes: int | None = None
    archive_fetched_at: datetime | None = None
    extraction_status: str | None = None
    extraction_excerpt: str | None = None
    extraction_page_count: int | None = None
    extraction_char_count: int | None = None
    extraction_text_sha256: str | None = None
    extraction_requires_ocr: bool | None = None
    extraction_truncated: bool | None = None
    extraction_parser: str | None = None

    model_config = ConfigDict(from_attributes=True)


class NewsInstrumentLinkRead(BaseModel):
    market: str
    symbol: str

    model_config = ConfigDict(from_attributes=True)


class NewsArticleRead(BaseModel):
    id: str
    title: str
    summary: str | None
    published_at: datetime
    canonical_url: str | None
    content_hash: str
    event_type: str
    importance: int
    source: NewsSourceRead
    source_document: SourceDocumentRead
    instrument_links: list[NewsInstrumentLinkRead]

    model_config = ConfigDict(from_attributes=True)
