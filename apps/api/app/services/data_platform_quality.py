"""把平台业务阻断事件记录到通用审计日志。

量化数据质量事实归 WealthQuant；本模块只保留 WealthOS 业务流程自己的阻断事件，
不再读写旧数据平台 ORM。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.auth import AuditLog

QUALITY_EVENT_ACTION = "platform.business_quality_issue"


@dataclass(frozen=True)
class PlatformQualityIssue:
    record: AuditLog

    @property
    def id(self) -> str:
        return self.record.id

    @property
    def title(self) -> str:
        return str(self.record.details.get("title", ""))

    @property
    def status(self) -> str:
        return str(self.record.details.get("status", "open"))


def _matching_issues(
    db: Session,
    *,
    asset_key: str | None = None,
    title: str | None = None,
    limit: int = 100,
) -> list[PlatformQualityIssue]:
    records = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.action == QUALITY_EVENT_ACTION)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.asc())
            .limit(limit)
        )
    )
    issues: list[PlatformQualityIssue] = []
    for record in records:
        details = record.details
        if details.get("status") not in {"open", "acknowledged"}:
            continue
        if asset_key is not None and details.get("asset_key") != asset_key:
            continue
        if title is not None and details.get("title") != title:
            continue
        issues.append(PlatformQualityIssue(record))
    return issues


def list_open_quality_issues(
    db: Session, *, asset_key: str | None = None, limit: int = 20
) -> list[PlatformQualityIssue]:
    return _matching_issues(db, asset_key=asset_key, limit=limit)


def find_open_quality_issue(
    db: Session,
    *,
    asset_key: str,
    title: str,
) -> PlatformQualityIssue | None:
    issues = _matching_issues(db, asset_key=asset_key, title=title)
    return issues[0] if issues else None


def open_quality_issue(
    db: Session,
    *,
    asset_key: str,
    title: str,
    description: str,
    actor: str,
    occurred_at: datetime,
) -> PlatformQualityIssue:
    existing = find_open_quality_issue(db, asset_key=asset_key, title=title)
    if existing is not None:
        return existing
    record = AuditLog(
        user_id=None,
        action=QUALITY_EVENT_ACTION,
        entity_type="platform_business_quality_issue",
        entity_id=None,
        message=description,
        details={
            "asset_key": asset_key,
            "title": title,
            "status": "open",
            "actor": actor,
            "occurred_at": occurred_at.isoformat(),
        },
        created_at=occurred_at,
    )
    db.add(record)
    db.flush()
    return PlatformQualityIssue(record)


def resolve_quality_issue(
    issue: PlatformQualityIssue,
    *,
    actor: str,
    resolution: str,
    resolved_at: datetime,
) -> None:
    issue.record.details = {
        **issue.record.details,
        "status": "resolved",
        "resolved_by": actor,
        "resolution": resolution,
        "resolved_at": resolved_at.isoformat(),
    }
