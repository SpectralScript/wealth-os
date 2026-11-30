from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.infrastructure.managed_data import DataSourceNotAdmittedError
from app.models import NewsArticle, NewsInstrumentLink, NewsSource, SourceDocument
from app.models.source_control import StandardDataImportReceipt
from app.services.news import import_news_csv
from tests.managed_data_fixtures import seed_managed_source


def build_session(*, source_enabled: bool = True) -> Session:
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
    session = session_local()
    seed_managed_source(session, "news_file_import", enabled=source_enabled)
    session.commit()
    return session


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
        receipt = db.scalar(select(StandardDataImportReceipt))
        assert receipt is not None and receipt.item_code == "external_news_documents"
        assert len(receipt.content_sha256) == 64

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


def test_资讯来源停用时不会打开导入文件(tmp_path) -> None:
    with build_session(source_enabled=False) as db:
        with pytest.raises(DataSourceNotAdmittedError, match="数据源"):
            import_news_csv(db, tmp_path / "不存在.csv")
        assert db.scalar(select(func.count()).select_from(NewsArticle)) == 0
