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
    content_excerpt: str | None = None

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
