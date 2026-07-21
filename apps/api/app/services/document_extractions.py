from __future__ import annotations

import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.artifacts.storage import ObjectStorage, build_object_storage
from app.core.config import Settings
from app.core.time import now_china
from app.models import DataJob, SourceDocumentArchive, SourceDocumentExtraction
from app.sandbox.executor import resource_limiter, sandbox_environment

PARSER_CODE = "pypdf"
PARSER_VERSION = "5-text-v1"
ERROR_LIMIT = 2000


class DocumentExtractionError(RuntimeError):
    pass


@dataclass(frozen=True)
class ExtractedPdfText:
    text: str
    page_count: int
    truncated: bool
    requires_ocr: bool


class PdfTextExtractor(Protocol):
    def extract(self, content: bytes) -> ExtractedPdfText: ...


@dataclass(frozen=True)
class ExtractionSummary:
    queued: int = 0
    completed: int = 0
    failed: int = 0
    exhausted: int = 0


class SubprocessPdfTextExtractor:
    def __init__(self, settings: Settings) -> None:
        self.timeout_seconds = settings.document_extraction_timeout_seconds
        self.max_pages = settings.document_extraction_max_pages
        self.max_chars = settings.document_extraction_max_chars

    def extract(self, content: bytes) -> ExtractedPdfText:
        api_root = Path(__file__).resolve().parents[2]
        output_limit = self.max_chars * 4 + 4096
        with tempfile.TemporaryDirectory(prefix="wealthquant-pdf-text-") as temp_dir:
            work_dir = Path(temp_dir)
            input_path = work_dir / "source.pdf"
            output_path = work_dir / "result.json"
            input_path.write_bytes(content)
            input_path.chmod(0o400)
            process = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "app.workers.pdf_text_runner",
                    str(input_path),
                    str(output_path),
                    str(self.max_pages),
                    str(self.max_chars),
                ],
                cwd=api_root,
                env=sandbox_environment(api_root),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=False,
                close_fds=True,
                start_new_session=True,
                preexec_fn=resource_limiter(
                    cpu_seconds=self.timeout_seconds,
                    memory_mb=256,
                    output_limit_bytes=output_limit,
                ),
            )
            try:
                _stdout, stderr = process.communicate(timeout=self.timeout_seconds)
            except subprocess.TimeoutExpired:
                if os.name == "posix":
                    os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                process.communicate()
                raise DocumentExtractionError("PDF 文本提取超过执行时限。") from None
            if process.returncode != 0:
                message = stderr.decode("utf-8", errors="replace").strip()[-1000:]
                raise DocumentExtractionError(f"PDF 文本提取失败：{message or '解析器异常。'}")
            try:
                payload = json.loads(output_path.read_text(encoding="utf-8"))
                return ExtractedPdfText(
                    text=str(payload["text"]),
                    page_count=int(payload["page_count"]),
                    truncated=bool(payload["truncated"]),
                    requires_ocr=bool(payload["requires_ocr"]),
                )
            except (FileNotFoundError, KeyError, TypeError, ValueError, json.JSONDecodeError):
                raise DocumentExtractionError("PDF 文本提取结果协议无效。") from None


def enqueue_document_extractions(db: Session, *, limit: int = 20) -> ExtractionSummary:
    archives = db.scalars(
        select(SourceDocumentArchive)
        .options(
            selectinload(SourceDocumentArchive.extractions),
            selectinload(SourceDocumentArchive.source_document),
        )
        .where(SourceDocumentArchive.status == "completed")
        .order_by(SourceDocumentArchive.fetched_at, SourceDocumentArchive.id)
        .limit(limit * 5)
        .with_for_update(skip_locked=True)
    ).all()
    queued = 0
    for archive in archives:
        if queued >= limit:
            break
        if archive.object_key is None or any(
            item.parser_code == PARSER_CODE and item.parser_version == PARSER_VERSION
            for item in archive.extractions
        ):
            continue
        evidence = archive.source_document.datahub_evidence
        job = DataJob(
            job_code=f"document-extraction:{archive.evidence_record_id}",
            provider_code=str(evidence.get("provider_code") or "unknown"),
            dataset="cn_stock_announcements",
            market="CN",
            symbols=[],
            job_type="document_text_extraction",
            status="queued",
            params={"archive_id": archive.id},
            lineage={
                "archive_id": archive.id,
                "archive_sha256": archive.sha256,
                "parser_code": PARSER_CODE,
                "parser_version": PARSER_VERSION,
            },
        )
        db.add(job)
        db.flush()
        db.add(
            SourceDocumentExtraction(
                archive=archive,
                job_id=job.id,
                parser_code=PARSER_CODE,
                parser_version=PARSER_VERSION,
                status="queued",
            )
        )
        queued += 1
    db.flush()
    return ExtractionSummary(queued=queued)


def process_document_extractions(
    db: Session,
    *,
    settings: Settings,
    extractor: PdfTextExtractor | None = None,
    storage: ObjectStorage | None = None,
    limit: int = 5,
    now: datetime | None = None,
) -> ExtractionSummary:
    current_time = now or now_china()
    rows = db.scalars(
        select(SourceDocumentExtraction)
        .options(selectinload(SourceDocumentExtraction.archive))
        .where(
            SourceDocumentExtraction.attempt_count < settings.document_extraction_max_attempts,
            or_(
                SourceDocumentExtraction.status == "queued",
                (
                    (SourceDocumentExtraction.status == "failed")
                    & (SourceDocumentExtraction.next_attempt_at.is_not(None))
                    & (SourceDocumentExtraction.next_attempt_at <= current_time)
                ),
            ),
        )
        .order_by(SourceDocumentExtraction.created_at, SourceDocumentExtraction.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    parser = extractor or SubprocessPdfTextExtractor(settings)
    object_storage = storage or build_object_storage(settings)
    completed = failed = exhausted = 0
    for row in rows:
        row.status = "running"
        row.attempt_count += 1
        row.updated_at = current_time
        job = db.get(DataJob, row.job_id)
        try:
            archive = row.archive
            if job is None or archive.object_key is None:
                raise DocumentExtractionError("文本提取任务或归档对象不存在。")
            job.status = "running"
            job.started_at = current_time
            job.finished_at = None
            job.error_message = None
            content = object_storage.get_bytes(
                object_key=archive.object_key,
                max_bytes=settings.document_archive_max_bytes,
                expected_sha256=archive.sha256,
            )
            result = parser.extract(content)
            row.status = "completed"
            row.page_count = result.page_count
            row.char_count = len(result.text)
            row.text_content = result.text
            row.text_sha256 = hashlib.sha256(result.text.encode("utf-8")).hexdigest()
            row.truncated = result.truncated
            row.requires_ocr = result.requires_ocr
            row.extracted_at = current_time
            row.next_attempt_at = None
            row.last_error = None
            job.status = "completed"
            job.finished_at = current_time
            job.records_fetched = 1
            job.records_inserted = 1
            job.records_failed = 0
            completed += 1
        except Exception as exc:
            error = str(exc)[:ERROR_LIMIT]
            row.status = "failed"
            row.last_error = error
            row.next_attempt_at = (
                current_time + timedelta(minutes=settings.document_archive_retry_minutes)
                if row.attempt_count < settings.document_extraction_max_attempts
                else None
            )
            if job is not None:
                job.status = "failed"
                job.finished_at = current_time
                job.records_failed = 1
                job.error_message = error
            failed += 1
            exhausted += int(row.next_attempt_at is None)
    db.flush()
    return ExtractionSummary(completed=completed, failed=failed, exhausted=exhausted)
