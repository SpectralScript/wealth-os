from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.application.research_documents import materialize_research_documents
from app.artifacts.storage import LocalObjectStorage
from app.core.config import Settings
from app.core.time import now_china
from app.db.base import Base
from app.models import (
    DataItemRecord,
    DataJob,
    SourceDocument,
    SourceDocumentArchive,
    SourceDocumentExtraction,
)
from app.services.document_archives import (
    DocumentArchiveError,
    FetchedDocument,
    HttpDocumentFetcher,
    enqueue_eligible_document_archives,
    process_due_document_archives,
    validate_document_url,
)
from app.services.document_extractions import (
    ExtractedPdfText,
    SubprocessPdfTextExtractor,
    enqueue_document_extractions,
    process_document_extractions,
)
from app.services.news import list_news_articles

PUBLIC_IP = "93.184.216.34"


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    Base.metadata.drop_all(engine)


def archive_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "document_archive_enabled": True,
        "document_archive_allowed_hosts": "disclosure.example.com",
        "artifact_local_root": str(tmp_path),
    }
    values.update(overrides)
    return Settings(**values)


def seed_document(db: Session, *, url: str = "https://disclosure.example.com/a/1.pdf") -> str:
    timestamp = now_china()
    record = DataItemRecord(
        data_item_code="cn_stock_announcements",
        provider_code="official_disclosure",
        record_key={"document_id": "notice-1"},
        key_hash="key-hash-1",
        values={
            "title": "年度报告",
            "url": url,
            "publish_time": timestamp.isoformat(),
            "instrument_code": "600000.SS",
        },
        lineage={"provider": "official_disclosure"},
        source_hash="source-hash-1",
        observed_at=timestamp,
        effective_at=timestamp,
        known_at=timestamp,
        ingested_at=timestamp,
    )
    db.add(record)
    db.flush()
    materialize_research_documents(db, records=[record])
    db.commit()
    return record.id


class SuccessfulFetcher:
    def fetch(self, url: str) -> FetchedDocument:
        return FetchedDocument(
            content=b"%PDF-1.7\narchived document",
            media_type="application/pdf",
            final_url=url,
        )


class FailingFetcher:
    def fetch(self, _url: str) -> FetchedDocument:
        raise DocumentArchiveError("上游暂时不可用。")


class SuccessfulTextExtractor:
    def extract(self, _content: bytes) -> ExtractedPdfText:
        return ExtractedPdfText(
            text="年度报告显示资产质量保持稳定，风险管理能力持续增强。",
            page_count=12,
            truncated=False,
            requires_ocr=False,
        )


class FailingTextExtractor:
    def extract(self, _content: bytes) -> ExtractedPdfText:
        raise RuntimeError("解析服务暂时不可用。")


def test_enqueue_is_evidence_versioned_and_idempotent(db: Session, tmp_path: Path) -> None:
    record_id = seed_document(db)
    settings = archive_settings(tmp_path)

    first = enqueue_eligible_document_archives(db, settings=settings)
    second = enqueue_eligible_document_archives(db, settings=settings)
    db.commit()

    assert first.queued == 1
    assert second.queued == 0
    archive = db.scalar(select(SourceDocumentArchive))
    assert archive is not None
    assert archive.evidence_record_id == record_id
    assert archive.status == "queued"
    job = db.get(DataJob, archive.job_id)
    assert job is not None
    assert job.job_type == "document_archive"
    assert job.params == {
        "source_document_id": archive.source_document_id,
        "evidence_record_id": record_id,
    }
    assert "source_url" not in job.params


def test_enqueue_rejects_non_allowlisted_source(db: Session, tmp_path: Path) -> None:
    seed_document(db, url="https://other.example.com/a/1.pdf")
    settings = archive_settings(tmp_path)

    summary = enqueue_eligible_document_archives(db, settings=settings)

    assert summary.queued == 0
    assert db.scalar(select(SourceDocumentArchive)) is None


def test_process_archives_pdf_with_checksum_and_lineage(db: Session, tmp_path: Path) -> None:
    seed_document(db)
    settings = archive_settings(tmp_path)
    enqueue_eligible_document_archives(db, settings=settings)
    storage = LocalObjectStorage(str(tmp_path))

    summary = process_due_document_archives(
        db,
        settings=settings,
        fetcher=SuccessfulFetcher(),
        storage=storage,
    )
    db.commit()

    assert summary.completed == 1
    assert summary.failed == 0
    archive = db.scalar(select(SourceDocumentArchive))
    assert archive is not None
    assert archive.status == "completed"
    assert archive.media_type == "application/pdf"
    assert archive.sha256 is not None
    assert archive.object_key is not None
    assert storage.get_bytes(
        object_key=archive.object_key,
        max_bytes=1024,
        expected_sha256=archive.sha256,
    ).startswith(b"%PDF-")
    job = db.get(DataJob, archive.job_id)
    assert job is not None
    assert job.status == "completed"
    assert job.records_fetched == 1
    assert job.lineage["sha256"] == archive.sha256
    document = db.get(SourceDocument, archive.source_document_id)
    assert document is not None
    assert document.archive_status == "completed"
    assert document.archive_sha256 == archive.sha256


def test_extracts_versioned_text_and_supports_bounded_search(db: Session, tmp_path: Path) -> None:
    seed_document(db)
    settings = archive_settings(tmp_path)
    storage = LocalObjectStorage(str(tmp_path))
    enqueue_eligible_document_archives(db, settings=settings)
    process_due_document_archives(
        db,
        settings=settings,
        fetcher=SuccessfulFetcher(),
        storage=storage,
    )

    queued = enqueue_document_extractions(db)
    processed = process_document_extractions(
        db,
        settings=settings,
        extractor=SuccessfulTextExtractor(),
        storage=storage,
    )
    duplicate = enqueue_document_extractions(db)
    db.commit()

    assert queued.queued == 1
    assert processed.completed == 1
    assert duplicate.queued == 0
    extraction = db.scalar(select(SourceDocumentExtraction))
    assert extraction is not None
    assert extraction.status == "completed"
    assert extraction.page_count == 12
    assert extraction.text_sha256 is not None
    assert [article.title for article in list_news_articles(db, query="风险管理")] == [
        "年度报告"
    ]
    assert list_news_articles(db, query="不存在的正文") == []


def test_subprocess_extractor_marks_image_only_pdf_for_ocr(tmp_path: Path) -> None:
    from io import BytesIO

    from pypdf import PdfWriter

    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(buffer)

    result = SubprocessPdfTextExtractor(archive_settings(tmp_path)).extract(buffer.getvalue())

    assert result.page_count == 1
    assert result.text == ""
    assert result.requires_ocr is True


def test_extraction_failure_schedules_retry_and_updates_job(db: Session, tmp_path: Path) -> None:
    seed_document(db)
    settings = archive_settings(
        tmp_path,
        document_extraction_max_attempts=2,
        document_archive_retry_minutes=15,
    )
    storage = LocalObjectStorage(str(tmp_path))
    enqueue_eligible_document_archives(db, settings=settings)
    process_due_document_archives(
        db,
        settings=settings,
        fetcher=SuccessfulFetcher(),
        storage=storage,
    )
    enqueue_document_extractions(db)
    first_at = now_china()

    failed = process_document_extractions(
        db,
        settings=settings,
        extractor=FailingTextExtractor(),
        storage=storage,
        now=first_at,
    )
    completed = process_document_extractions(
        db,
        settings=settings,
        extractor=SuccessfulTextExtractor(),
        storage=storage,
        now=first_at + timedelta(minutes=15),
    )
    db.commit()

    assert failed.failed == 1 and failed.exhausted == 0
    assert completed.completed == 1
    extraction = db.scalar(select(SourceDocumentExtraction))
    assert extraction is not None
    assert extraction.status == "completed"
    assert extraction.attempt_count == 2
    assert extraction.last_error is None
    job = db.get(DataJob, extraction.job_id)
    assert job is not None
    assert job.status == "completed"
    assert job.error_message is None
    assert job.records_failed == 0


def test_process_schedules_retry_then_exhausts_attempts(db: Session, tmp_path: Path) -> None:
    seed_document(db)
    settings = archive_settings(
        tmp_path,
        document_archive_max_attempts=2,
        document_archive_retry_minutes=15,
    )
    enqueue_eligible_document_archives(db, settings=settings)
    first_at = now_china()

    first = process_due_document_archives(
        db,
        settings=settings,
        fetcher=FailingFetcher(),
        storage=LocalObjectStorage(str(tmp_path)),
        now=first_at,
    )
    second = process_due_document_archives(
        db,
        settings=settings,
        fetcher=FailingFetcher(),
        storage=LocalObjectStorage(str(tmp_path)),
        now=first_at + timedelta(minutes=15),
    )
    db.commit()

    assert first.completed == 0 and first.failed == 1 and first.exhausted == 0
    assert second.completed == 0 and second.failed == 1 and second.exhausted == 1
    archive = db.scalar(select(SourceDocumentArchive))
    assert archive is not None
    assert archive.status == "failed"
    assert archive.attempt_count == 2
    assert archive.next_attempt_at is None
    assert archive.last_error == "上游暂时不可用。"


def test_url_validation_rejects_private_dns_resolution() -> None:
    with pytest.raises(DocumentArchiveError, match="非公网地址"):
        validate_document_url(
            "https://disclosure.example.com/a.pdf",
            allowed_hosts=frozenset({"disclosure.example.com"}),
            resolver=lambda _host, _port: ("127.0.0.1",),
        )


def test_http_fetcher_revalidates_redirect_host(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302,
            headers={"location": "https://private.example.com/secret.pdf"},
            request=request,
        )

    settings = archive_settings(tmp_path)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    fetcher = HttpDocumentFetcher(
        settings,
        resolver=lambda _host, _port: (PUBLIC_IP,),
        client=client,
    )

    with pytest.raises(DocumentArchiveError, match="不在归档白名单"):
        fetcher.fetch("https://disclosure.example.com/a.pdf")


def test_http_fetcher_rejects_oversized_pdf(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "application/pdf"},
            content=b"not-a-pdf" * 200,
            request=request,
        )

    settings = archive_settings(tmp_path, document_archive_max_bytes=1024)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    fetcher = HttpDocumentFetcher(
        settings,
        resolver=lambda _host, _port: (PUBLIC_IP,),
        client=client,
    )

    with pytest.raises(DocumentArchiveError, match="大小超过"):
        fetcher.fetch("https://disclosure.example.com/a.pdf")
