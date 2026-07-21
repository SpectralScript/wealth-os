import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DataItemRecord,
    Instrument,
    NewsArticle,
    NewsInstrumentLink,
    NewsSource,
    SourceDocument,
)

RESEARCH_DOCUMENT_DATA_ITEMS = {
    "cn_stock_announcements": ("announcement", 6),
    "cn_stock_news": ("news", 4),
}
CHINA_TIMEZONE = ZoneInfo("Asia/Shanghai")
CONTENT_EXCERPT_LIMIT = 1000


@dataclass(frozen=True)
class ResearchDocumentMaterializationSummary:
    created: int
    updated: int
    skipped: int
    linked_instruments: int


def materialize_research_documents(
    db: Session,
    *,
    records: Sequence[DataItemRecord],
) -> ResearchDocumentMaterializationSummary:
    created = 0
    updated = 0
    skipped = 0
    linked_instruments = 0

    for record in records:
        event_defaults = RESEARCH_DOCUMENT_DATA_ITEMS.get(record.data_item_code)
        if event_defaults is None:
            continue
        title = text_value(record.values.get("title"))
        if title is None:
            skipped += 1
            continue

        source = get_or_create_datahub_news_source(db, provider_code=record.provider_code)
        document = find_research_source_document(db, source=source, record=record)
        published_at = research_document_published_at(record)
        original_url = https_url(record.values.get("url"))
        content = text_value(record.values.get("content"))
        raw_payload: dict[str, object] = {
            "datahub_evidence": {
                "record_id": record.id,
                "data_item_code": record.data_item_code,
                "provider_code": record.provider_code,
                "source_hash": record.source_hash,
                "known_at": record.known_at.isoformat(),
                "ingested_at": record.ingested_at.isoformat(),
                "lineage": record.lineage,
            },
            "content": content,
        }
        if document is None:
            document = SourceDocument(
                source=source,
                external_id=research_document_external_id(record),
                title=title,
                published_at=published_at,
                canonical_url=original_url,
                content_hash=record.source_hash,
                document_url=original_url,
                raw_payload=raw_payload,
            )
            db.add(document)
            db.flush()
            created += 1
        else:
            document.external_id = research_document_external_id(record)
            document.title = title
            document.published_at = published_at
            document.canonical_url = original_url
            document.content_hash = record.source_hash
            document.document_url = original_url
            document.raw_payload = raw_payload
            updated += 1

        event_type, importance = event_defaults
        article = document.article
        if article is None:
            article = NewsArticle(
                source_document=document,
                title=title,
                summary=content_excerpt(content),
                published_at=published_at,
                canonical_url=original_url,
                content_hash=record.source_hash,
                event_type=event_type,
                importance=importance,
            )
            db.add(article)
            db.flush()
        else:
            article.title = title
            article.summary = content_excerpt(content)
            article.published_at = published_at
            article.canonical_url = original_url
            article.content_hash = record.source_hash
            article.event_type = event_type
            article.importance = importance

        instrument_code = text_value(record.values.get("instrument_code"))
        if instrument_code is not None and ensure_research_instrument_link(
            db,
            article=article,
            instrument_code=instrument_code,
        ):
            linked_instruments += 1

    db.flush()
    return ResearchDocumentMaterializationSummary(
        created=created,
        updated=updated,
        skipped=skipped,
        linked_instruments=linked_instruments,
    )


def get_or_create_datahub_news_source(
    db: Session,
    *,
    provider_code: str,
) -> NewsSource:
    code = datahub_news_source_code(provider_code)
    source = db.scalar(select(NewsSource).where(NewsSource.code == code))
    if source is not None:
        return source
    source = NewsSource(
        code=code,
        name=f"{provider_code} DataHub",
        source_type="datahub",
        config={"provider_code": provider_code},
    )
    db.add(source)
    db.flush()
    return source


def find_research_source_document(
    db: Session,
    *,
    source: NewsSource,
    record: DataItemRecord,
) -> SourceDocument | None:
    external_id = research_document_external_id(record)
    document = db.scalar(
        select(SourceDocument).where(
            SourceDocument.source_id == source.id,
            SourceDocument.external_id == external_id,
        )
    )
    if document is not None:
        return document

    original_url = https_url(record.values.get("url"))
    if original_url is not None:
        document = db.scalar(
            select(SourceDocument).where(
                SourceDocument.source_id == source.id,
                SourceDocument.canonical_url == original_url,
            )
        )
        if document is not None:
            return document

    return db.scalar(
        select(SourceDocument).where(
            SourceDocument.source_id == source.id,
            SourceDocument.content_hash == record.source_hash,
        )
    )


def ensure_research_instrument_link(
    db: Session,
    *,
    article: NewsArticle,
    instrument_code: str,
) -> bool:
    instrument = db.scalar(
        select(Instrument).where(Instrument.symbol == instrument_code).order_by(Instrument.id)
    )
    market = (
        instrument.market.code if instrument is not None else infer_market_code(instrument_code)
    )
    existing = db.scalar(
        select(NewsInstrumentLink).where(
            NewsInstrumentLink.article == article,
            NewsInstrumentLink.market == market,
            NewsInstrumentLink.symbol == instrument_code,
        )
    )
    if existing is not None:
        return False
    db.add(
        NewsInstrumentLink(
            article=article,
            market=market,
            symbol=instrument_code,
        )
    )
    db.flush()
    return True


def research_document_external_id(record: DataItemRecord) -> str:
    document_id = text_value(record.record_key.get("document_id"))
    return document_id or record.id


def research_document_published_at(record: DataItemRecord) -> datetime:
    value = text_value(record.values.get("publish_time"))
    if value is None:
        return record.known_at
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed_date = date.fromisoformat(value)
        except ValueError:
            return record.known_at
        return datetime.combine(parsed_date, time.min, tzinfo=CHINA_TIMEZONE)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=CHINA_TIMEZONE)


def content_excerpt(content: str | None) -> str | None:
    if content is None:
        return None
    normalized = " ".join(content.split())
    if not normalized:
        return None
    return normalized[:CONTENT_EXCERPT_LIMIT]


def https_url(value: object) -> str | None:
    url = text_value(value)
    return url if url is not None and url.startswith("https://") else None


def text_value(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def datahub_news_source_code(provider_code: str) -> str:
    value = f"datahub:{provider_code}"
    if len(value) <= 80:
        return value
    digest = hashlib.sha256(provider_code.encode("utf-8")).hexdigest()[:12]
    return f"datahub:{provider_code[:59]}:{digest}"


def infer_market_code(instrument_code: str) -> str:
    suffix = instrument_code.rsplit(".", maxsplit=1)[-1].upper()
    if suffix in {"BJ", "SH", "SZ"}:
        return "CN"
    return suffix if suffix != instrument_code.upper() else "UNKNOWN"
