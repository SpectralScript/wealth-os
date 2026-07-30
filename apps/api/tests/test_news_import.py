from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models import NewsArticle, NewsInstrumentLink, NewsSource, SourceDocument
from app.services.news import import_news_csv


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


def fixture_path() -> Path:
    return Path(__file__).resolve().parent / "fixtures" / "news_csv" / "news.csv"


def test_import_news_csv_creates_articles_documents_and_links() -> None:
    with build_session() as db:
        summary = import_news_csv(db, fixture_path())
        db.commit()

        source_count = db.scalar(select(func.count()).select_from(NewsSource))
        document_count = db.scalar(select(func.count()).select_from(SourceDocument))
        article_count = db.scalar(select(func.count()).select_from(NewsArticle))
        link_count = db.scalar(select(func.count()).select_from(NewsInstrumentLink))

    assert summary.created == 2
    assert summary.updated == 0
    assert summary.skipped == 0
    assert source_count == 1
    assert document_count == 2
    assert article_count == 2
    assert link_count == 2


def test_import_news_csv_is_idempotent_and_updates_existing_articles() -> None:
    with build_session() as db:
        first_summary = import_news_csv(db, fixture_path())
        second_summary = import_news_csv(db, fixture_path())
        db.commit()

        document_count = db.scalar(select(func.count()).select_from(SourceDocument))
        article_count = db.scalar(select(func.count()).select_from(NewsArticle))
        link_count = db.scalar(select(func.count()).select_from(NewsInstrumentLink))

    assert first_summary.created == 2
    assert first_summary.updated == 0
    assert first_summary.skipped == 0
    assert second_summary.created == 0
    assert second_summary.updated == 2
    assert second_summary.skipped == 0
    assert document_count == 2
    assert article_count == 2
    assert link_count == 2


def test_import_news_csv_deduplicates_repeated_instrument_links() -> None:
    with build_session() as db:
        import_news_csv(db, fixture_path())
        db.commit()

        article = db.scalar(
            select(NewsArticle).where(NewsArticle.content_hash == "hash-notice-001")
        )
        link_count = db.scalar(
            select(func.count())
            .select_from(NewsInstrumentLink)
            .where(NewsInstrumentLink.article == article)
        )

    assert article is not None
    assert link_count == 1
