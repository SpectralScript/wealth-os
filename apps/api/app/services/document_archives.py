from __future__ import annotations

import hashlib
import ipaddress
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import PurePosixPath
from typing import Protocol
from urllib.parse import urljoin, urlparse

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.artifacts.storage import ObjectStorage, build_object_storage
from app.core.config import Settings
from app.core.time import now_china
from app.models import DataJob, SourceDocument, SourceDocumentArchive

ARCHIVE_DATA_ITEM_CODE = "cn_stock_announcements"
MAX_REDIRECTS = 3
ERROR_LIMIT = 2000
DnsResolver = Callable[[str, int], Iterable[str]]


class DocumentArchiveError(RuntimeError):
    pass


@dataclass(frozen=True)
class FetchedDocument:
    content: bytes
    media_type: str
    final_url: str


class DocumentFetcher(Protocol):
    def fetch(self, url: str) -> FetchedDocument: ...


@dataclass(frozen=True)
class DocumentArchiveEnqueueSummary:
    queued: int
    skipped: int


@dataclass(frozen=True)
class DocumentArchiveProcessSummary:
    completed: int
    failed: int
    exhausted: int


class HttpDocumentFetcher:
    def __init__(
        self,
        settings: Settings,
        *,
        resolver: DnsResolver | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.allowed_hosts = settings.allowed_document_archive_hosts
        self.max_bytes = settings.document_archive_max_bytes
        self.resolver = resolver or resolve_host_addresses
        self.client = client or httpx.Client(
            follow_redirects=False,
            timeout=settings.document_archive_timeout_seconds,
            trust_env=False,
        )
        self._owns_client = client is None

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def __enter__(self) -> HttpDocumentFetcher:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()

    def fetch(self, url: str) -> FetchedDocument:
        current_url = url
        for redirect_count in range(MAX_REDIRECTS + 1):
            validate_document_url(
                current_url,
                allowed_hosts=self.allowed_hosts,
                resolver=self.resolver,
            )
            try:
                with self.client.stream("GET", current_url) as response:
                    if response.is_redirect:
                        if redirect_count >= MAX_REDIRECTS:
                            raise DocumentArchiveError("原文下载重定向次数超过上限。")
                        location = response.headers.get("location")
                        if not location:
                            raise DocumentArchiveError("原文下载重定向缺少 Location。")
                        current_url = urljoin(current_url, location)
                        continue
                    response.raise_for_status()
                    media_type = response.headers.get("content-type", "").split(";", 1)[0]
                    if media_type.strip().lower() != "application/pdf":
                        raise DocumentArchiveError("原文响应不是 application/pdf。")
                    content_length = response.headers.get("content-length")
                    if content_length is not None:
                        try:
                            declared_size = int(content_length)
                        except ValueError:
                            raise DocumentArchiveError("原文响应 Content-Length 无效。") from None
                        if declared_size > self.max_bytes:
                            raise DocumentArchiveError("原文大小超过归档上限。")
                    chunks: list[bytes] = []
                    size = 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > self.max_bytes:
                            raise DocumentArchiveError("原文大小超过归档上限。")
                        chunks.append(chunk)
            except DocumentArchiveError:
                raise
            except (httpx.HTTPError, OSError) as exc:
                raise DocumentArchiveError(f"原文下载失败：{exc}") from None

            content = b"".join(chunks)
            if not content.startswith(b"%PDF-"):
                raise DocumentArchiveError("原文内容不是有效的 PDF 文件头。")
            return FetchedDocument(
                content=content,
                media_type="application/pdf",
                final_url=current_url,
            )
        raise DocumentArchiveError("原文下载重定向次数超过上限。")


def validate_document_url(
    url: str,
    *,
    allowed_hosts: frozenset[str],
    resolver: DnsResolver,
) -> None:
    parsed = urlparse(url)
    try:
        port = parsed.port
    except ValueError:
        raise DocumentArchiveError("原文 URL 端口无效。") from None
    host = parsed.hostname
    if (
        parsed.scheme != "https"
        or host is None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or port not in {None, 443}
    ):
        raise DocumentArchiveError("原文 URL 必须是无凭证和片段的标准 HTTPS 地址。")
    normalized_host = host.lower().rstrip(".")
    if normalized_host not in allowed_hosts:
        raise DocumentArchiveError("原文 URL 主机不在归档白名单中。")
    try:
        addresses = tuple(resolver(normalized_host, 443))
    except OSError as exc:
        raise DocumentArchiveError(f"原文 URL 主机解析失败：{exc}") from None
    if not addresses:
        raise DocumentArchiveError("原文 URL 主机没有可用地址。")
    for address in addresses:
        try:
            resolved_ip = ipaddress.ip_address(address)
        except ValueError:
            raise DocumentArchiveError("原文 URL 主机解析结果不是有效 IP。") from None
        if not resolved_ip.is_global:
            raise DocumentArchiveError("原文 URL 主机解析到非公网地址。")


def resolve_host_addresses(host: str, port: int) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                str(sockaddr[0])
                for _family, _type, _proto, _canonname, sockaddr in socket.getaddrinfo(
                    host,
                    port,
                    type=socket.SOCK_STREAM,
                )
            }
        )
    )


def enqueue_eligible_document_archives(
    db: Session,
    *,
    settings: Settings,
    limit: int = 50,
) -> DocumentArchiveEnqueueSummary:
    if not settings.document_archive_enabled:
        return DocumentArchiveEnqueueSummary(queued=0, skipped=0)
    documents = db.scalars(
        select(SourceDocument)
        .options(selectinload(SourceDocument.source), selectinload(SourceDocument.archives))
        .order_by(SourceDocument.published_at.desc(), SourceDocument.id)
        .limit(max(limit * 10, limit))
        .with_for_update(skip_locked=True)
    ).all()
    queued = 0
    skipped = 0
    for document in documents:
        if queued >= limit:
            break
        evidence = document.datahub_evidence
        evidence_record_id = document.evidence_record_id
        source_url = document.document_url
        provider_code = evidence.get("provider_code")
        if (
            document.source.source_type != "datahub"
            or document.evidence_data_item_code != ARCHIVE_DATA_ITEM_CODE
            or evidence_record_id is None
            or not isinstance(provider_code, str)
            or not is_eligible_pdf_url(
                source_url,
                allowed_hosts=settings.allowed_document_archive_hosts,
            )
        ):
            skipped += 1
            continue
        if any(archive.evidence_record_id == evidence_record_id for archive in document.archives):
            skipped += 1
            continue
        job = DataJob(
            job_code=f"document-archive:{evidence_record_id}",
            provider_code=provider_code,
            dataset=ARCHIVE_DATA_ITEM_CODE,
            market="CN",
            symbols=[],
            job_type="document_archive",
            status="queued",
            params={
                "source_document_id": document.id,
                "evidence_record_id": evidence_record_id,
            },
            lineage={
                "source_document_id": document.id,
                "evidence_record_id": evidence_record_id,
                "source_hash": evidence.get("source_hash"),
                "archive_contract": "source-document-pdf-v1",
            },
        )
        db.add(job)
        db.flush()
        archive = SourceDocumentArchive(
            source_document=document,
            evidence_record_id=evidence_record_id,
            job_id=job.id,
            source_url=source_url,
            status="queued",
        )
        db.add(archive)
        queued += 1
    db.flush()
    return DocumentArchiveEnqueueSummary(queued=queued, skipped=skipped)


def is_eligible_pdf_url(url: str | None, *, allowed_hosts: frozenset[str]) -> bool:
    if url is None:
        return False
    parsed = urlparse(url)
    try:
        port = parsed.port
    except ValueError:
        return False
    host = parsed.hostname.lower().rstrip(".") if parsed.hostname else None
    return (
        parsed.scheme == "https"
        and host in allowed_hosts
        and parsed.username is None
        and parsed.password is None
        and not parsed.fragment
        and port in {None, 443}
        and PurePosixPath(parsed.path).suffix.lower() == ".pdf"
    )


def process_due_document_archives(
    db: Session,
    *,
    settings: Settings,
    fetcher: DocumentFetcher | None = None,
    storage: ObjectStorage | None = None,
    limit: int = 10,
    now: datetime | None = None,
) -> DocumentArchiveProcessSummary:
    if not settings.document_archive_enabled:
        return DocumentArchiveProcessSummary(completed=0, failed=0, exhausted=0)
    current_time = now or now_china()
    archives = db.scalars(
        select(SourceDocumentArchive)
        .where(
            SourceDocumentArchive.attempt_count < settings.document_archive_max_attempts,
            or_(
                SourceDocumentArchive.status == "queued",
                (
                    (SourceDocumentArchive.status == "failed")
                    & (SourceDocumentArchive.next_attempt_at.is_not(None))
                    & (SourceDocumentArchive.next_attempt_at <= current_time)
                ),
            ),
        )
        .order_by(SourceDocumentArchive.created_at, SourceDocumentArchive.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    archive_fetcher = fetcher or HttpDocumentFetcher(settings)
    archive_storage = storage or build_object_storage(settings)
    completed = 0
    failed = 0
    exhausted = 0
    try:
        for archive in archives:
            archive.status = "running"
            archive.attempt_count += 1
            archive.updated_at = current_time
            job = db.get(DataJob, archive.job_id)
            if job is None:
                _record_archive_failure(
                    archive,
                    job=None,
                    error="原文归档任务记录不存在。",
                    settings=settings,
                    current_time=current_time,
                )
                failed += 1
                exhausted += int(archive.next_attempt_at is None)
                continue
            job.status = "running"
            job.started_at = current_time
            job.finished_at = None
            job.error_message = None
            try:
                fetched = archive_fetcher.fetch(archive.source_url)
                checksum = hashlib.sha256(fetched.content).hexdigest()
                object_key = archive_object_key(archive, checksum=checksum)
                stored = archive_storage.put_bytes(
                    object_key=object_key,
                    content=fetched.content,
                    media_type=fetched.media_type,
                )
                if stored.sha256 != checksum:
                    raise DocumentArchiveError("对象存储返回的归档校验和不一致。")
                archive.status = "completed"
                archive.storage_backend = stored.backend
                archive.bucket = stored.bucket
                archive.object_key = stored.object_key
                archive.media_type = fetched.media_type
                archive.size_bytes = stored.size_bytes
                archive.sha256 = checksum
                archive.fetched_at = current_time
                archive.next_attempt_at = None
                archive.last_error = None
                archive.updated_at = current_time
                job.status = "completed"
                job.finished_at = current_time
                job.records_fetched = 1
                job.records_inserted = 1
                job.records_failed = 0
                job.lineage = {
                    **job.lineage,
                    "final_url": fetched.final_url,
                    "object_key": stored.object_key,
                    "sha256": checksum,
                    "size_bytes": stored.size_bytes,
                }
                completed += 1
            except Exception as exc:
                _record_archive_failure(
                    archive,
                    job=job,
                    error=document_archive_error_message(exc),
                    settings=settings,
                    current_time=current_time,
                )
                failed += 1
                exhausted += int(archive.next_attempt_at is None)
        db.flush()
    finally:
        close = getattr(archive_fetcher, "close", None)
        if fetcher is None and callable(close):
            close()
    return DocumentArchiveProcessSummary(
        completed=completed,
        failed=failed,
        exhausted=exhausted,
    )


def archive_object_key(archive: SourceDocumentArchive, *, checksum: str) -> str:
    return (
        f"research-documents/{archive.source_document_id}/"
        f"{archive.evidence_record_id}/{checksum}.pdf"
    )


def _record_archive_failure(
    archive: SourceDocumentArchive,
    *,
    job: DataJob | None,
    error: str,
    settings: Settings,
    current_time: datetime,
) -> None:
    archive.status = "failed"
    archive.last_error = error[:ERROR_LIMIT]
    archive.updated_at = current_time
    archive.next_attempt_at = (
        current_time + timedelta(minutes=settings.document_archive_retry_minutes)
        if archive.attempt_count < settings.document_archive_max_attempts
        else None
    )
    if job is not None:
        job.status = "failed"
        job.finished_at = current_time
        job.records_failed = 1
        job.error_message = archive.last_error


def document_archive_error_message(exc: Exception) -> str:
    if isinstance(exc, DocumentArchiveError):
        return str(exc)
    return f"原文归档失败：{exc}"
