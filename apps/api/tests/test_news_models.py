from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import NewsArticle, NewsInstrumentLink, NewsSource, SourceDocument


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


def create_source(db: Session) -> NewsSource:
    source = NewsSource(
        code="exchange_notice",
        name="交易所公告",
        source_type="csv",
    )
    db.add(source)
    db.flush()
    return source


def create_document(
    source: NewsSource,
    *,
    external_id: str,
    canonical_url: str | None,
    content_hash: str,
) -> SourceDocument:
    return SourceDocument(
        source=source,
        external_id=external_id,
        title="浦发银行发布年度报告",
        published_at=datetime(2026, 5, 15, 9, 30, tzinfo=UTC),
        canonical_url=canonical_url,
        content_hash=content_hash,
        document_url="https://example.test/document.pdf",
    )


def create_article(document: SourceDocument) -> NewsArticle:
    return NewsArticle(
        source_document=document,
        title=document.title,
        summary="年度报告摘要",
        published_at=document.published_at,
        canonical_url=document.canonical_url,
        content_hash=document.content_hash,
        event_type="earnings",
        importance=4,
    )


def test_source_document_external_id_is_unique_per_source() -> None:
    with build_session() as db:
        source = create_source(db)
        db.add(
            create_document(
                source,
                external_id="notice-001",
                canonical_url="https://example.test/notices/001",
                content_hash="hash-001",
            )
        )
        db.commit()

        db.add(
            create_document(
                source,
                external_id="notice-001",
                canonical_url="https://example.test/notices/002",
                content_hash="hash-002",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_source_document_canonical_url_is_unique_per_source() -> None:
    with build_session() as db:
        source = create_source(db)
        db.add(
            create_document(
                source,
                external_id="notice-001",
                canonical_url="https://example.test/notices/001",
                content_hash="hash-001",
            )
        )
        db.commit()

        db.add(
            create_document(
                source,
                external_id="notice-002",
                canonical_url="https://example.test/notices/001",
                content_hash="hash-002",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_source_document_content_hash_deduplicates_when_url_is_empty() -> None:
    with build_session() as db:
        source = create_source(db)
        db.add_all(
            [
                create_document(
                    source,
                    external_id="notice-001",
                    canonical_url=None,
                    content_hash="hash-001",
                ),
                create_document(
                    source,
                    external_id="notice-002",
                    canonical_url=None,
                    content_hash="hash-002",
                ),
            ]
        )
        db.commit()

        db.add(
            create_document(
                source,
                external_id="notice-003",
                canonical_url=None,
                content_hash="hash-001",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_news_instrument_link_is_unique_by_article_market_symbol() -> None:
    with build_session() as db:
        source = create_source(db)
        document = create_document(
            source,
            external_id="notice-001",
            canonical_url="https://example.test/notices/001",
            content_hash="hash-001",
        )
        article = create_article(document)
        db.add(article)
        db.flush()

        db.add(
            NewsInstrumentLink(
                article=article,
                market="CN",
                symbol="600000.SS",
            )
        )
        db.commit()

        db.add(
            NewsInstrumentLink(
                article=article,
                market="CN",
                symbol="600000.SS",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
