import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import (
    NewsArticle,
    NewsInstrumentLink,
    NewsSource,
    SourceDocument,
    SourceDocumentArchive,
)


@dataclass(frozen=True)
class NewsImportSummary:
    created: int
    updated: int
    skipped: int


class SourceDocumentValues(TypedDict):
    external_id: str
    title: str
    published_at: datetime
    canonical_url: str | None
    content_hash: str
    document_url: str | None
    raw_payload: dict[str, object]


class ArticleValues(TypedDict):
    title: str
    summary: str | None
    published_at: datetime
    canonical_url: str | None
    content_hash: str
    event_type: str
    importance: int


def import_news_csv(db: Session, input_file: Path) -> NewsImportSummary:
    created = 0
    updated = 0
    skipped = 0
    counted_document_ids: set[str] = set()

    with input_file.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            if not row:
                skipped += 1
                continue

            source_code = require_value(row, "source_code")
            source = get_or_create_source(db, source_code)
            document = find_source_document(db, source=source, row=row)
            document_existed = document is not None
            if document is None:
                document = SourceDocument(source=source, **document_values(row))
                db.add(document)
                db.flush()
            else:
                update_source_document(document, row)

            article = document.article
            if article is None:
                article = NewsArticle(source_document=document, **article_values(row))
                db.add(article)
                db.flush()
            else:
                update_news_article(article, row)

            if document.id not in counted_document_ids:
                if document_existed:
                    updated += 1
                else:
                    created += 1
                counted_document_ids.add(document.id)

            ensure_instrument_link(db, article=article, row=row)

    return NewsImportSummary(created=created, updated=updated, skipped=skipped)


def list_news_articles(
    db: Session,
    *,
    market: str | None = None,
    symbol: str | None = None,
    event_type: str | None = None,
    importance_min: int | None = None,
    query: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[NewsArticle]:
    statement = select(NewsArticle).options(
        selectinload(NewsArticle.source_document).selectinload(SourceDocument.source),
        selectinload(NewsArticle.source_document)
        .selectinload(SourceDocument.archives)
        .selectinload(SourceDocumentArchive.extractions),
        selectinload(NewsArticle.instrument_links),
    )
    if market is not None or symbol is not None:
        statement = statement.join(NewsArticle.instrument_links).distinct()
    if market is not None:
        statement = statement.where(NewsInstrumentLink.market == market)
    if symbol is not None:
        statement = statement.where(NewsInstrumentLink.symbol == symbol)
    if event_type is not None:
        statement = statement.where(NewsArticle.event_type == event_type)
    if importance_min is not None:
        statement = statement.where(NewsArticle.importance >= importance_min)

    statement = statement.order_by(NewsArticle.published_at.desc())
    if query is None:
        return list(db.scalars(statement.limit(limit).offset(offset)))
    candidates = list(db.scalars(statement.limit(500)))
    normalized_query = query.casefold()
    matched = [
        article for article in candidates if article_matches_query(article, normalized_query)
    ]
    return matched[offset : offset + limit]


def get_news_article(db: Session, article_id: str) -> NewsArticle | None:
    return db.scalar(
        select(NewsArticle)
        .options(
            selectinload(NewsArticle.source_document).selectinload(SourceDocument.source),
            selectinload(NewsArticle.source_document)
            .selectinload(SourceDocument.archives)
            .selectinload(SourceDocumentArchive.extractions),
            selectinload(NewsArticle.instrument_links),
        )
        .where(NewsArticle.id == article_id)
    )


def article_matches_query(article: NewsArticle, query: str) -> bool:
    extraction = article.source_document.current_extraction
    values = (article.title, article.summary, extraction.text_content if extraction else None)
    return any(query in value.casefold() for value in values if value)


def get_or_create_source(db: Session, source_code: str) -> NewsSource:
    source = db.scalar(select(NewsSource).where(NewsSource.code == source_code))
    if source is not None:
        return source

    source = NewsSource(code=source_code, name=source_code, source_type="csv")
    db.add(source)
    db.flush()
    return source


def find_source_document(
    db: Session,
    *,
    source: NewsSource,
    row: dict[str, str | None],
) -> SourceDocument | None:
    external_id = require_value(row, "external_id")
    document = db.scalar(
        select(SourceDocument).where(
            SourceDocument.source == source,
            SourceDocument.external_id == external_id,
        )
    )
    if document is not None:
        return document

    canonical_url = optional_value(row, "canonical_url")
    if canonical_url is not None:
        document = db.scalar(
            select(SourceDocument).where(
                SourceDocument.source == source,
                SourceDocument.canonical_url == canonical_url,
            )
        )
        if document is not None:
            return document

    content_hash = require_value(row, "content_hash")
    return db.scalar(
        select(SourceDocument).where(
            SourceDocument.source == source,
            SourceDocument.content_hash == content_hash,
        )
    )


def document_values(row: dict[str, str | None]) -> SourceDocumentValues:
    return {
        "external_id": require_value(row, "external_id"),
        "title": require_value(row, "title"),
        "published_at": parse_datetime(require_value(row, "published_at")),
        "canonical_url": optional_value(row, "canonical_url"),
        "content_hash": require_value(row, "content_hash"),
        "document_url": optional_value(row, "document_url"),
        "raw_payload": {key: value for key, value in row.items()},
    }


def update_source_document(document: SourceDocument, row: dict[str, str | None]) -> None:
    values = document_values(row)
    document.external_id = values["external_id"]
    document.title = values["title"]
    document.published_at = values["published_at"]
    document.canonical_url = values["canonical_url"]
    document.content_hash = values["content_hash"]
    document.document_url = values["document_url"]
    document.raw_payload = values["raw_payload"]


def article_values(row: dict[str, str | None]) -> ArticleValues:
    return {
        "title": require_value(row, "title"),
        "summary": optional_value(row, "summary"),
        "published_at": parse_datetime(require_value(row, "published_at")),
        "canonical_url": optional_value(row, "canonical_url"),
        "content_hash": require_value(row, "content_hash"),
        "event_type": require_value(row, "event_type"),
        "importance": int(require_value(row, "importance")),
    }


def update_news_article(article: NewsArticle, row: dict[str, str | None]) -> None:
    values = article_values(row)
    article.title = values["title"]
    article.summary = values["summary"]
    article.published_at = values["published_at"]
    article.canonical_url = values["canonical_url"]
    article.content_hash = values["content_hash"]
    article.event_type = values["event_type"]
    article.importance = values["importance"]


def ensure_instrument_link(
    db: Session,
    *,
    article: NewsArticle,
    row: dict[str, str | None],
) -> None:
    market = require_value(row, "market")
    symbol = require_value(row, "symbol")
    existing = db.scalar(
        select(NewsInstrumentLink).where(
            NewsInstrumentLink.article == article,
            NewsInstrumentLink.market == market,
            NewsInstrumentLink.symbol == symbol,
        )
    )
    if existing is not None:
        return

    db.add(NewsInstrumentLink(article=article, market=market, symbol=symbol))
    db.flush()


def require_value(row: dict[str, str | None], field: str) -> str:
    value = row.get(field)
    if value is None or value.strip() == "":
        raise ValueError(f"CSV 字段 {field} 不能为空。")
    return value.strip()


def optional_value(row: dict[str, str | None], field: str) -> str | None:
    value = row.get(field)
    if value is None or value.strip() == "":
        return None
    return value.strip()


def parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
