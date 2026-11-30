"""读写私有、可复算的政策资金研究。"""

from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from pydantic import TypeAdapter
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from wealth_quant.research.studies.policy_capital import assess_policy_capital
from wealth_quant.research.studies.policy_capital.contracts import (
    VERSION,
    Mode,
    PolicyCapitalReport,
)

from app.domain.risk_execution import content_hash
from app.infrastructure.managed_data import (
    record_standard_data_import,
    require_standard_data_admission,
)
from app.models.policy_capital import PolicyCapitalSnapshot
from app.schemas.policy_capital import (
    PolicyCapitalDetail,
    PolicyCapitalInput,
    PolicyCapitalPage,
    PolicyCapitalSaved,
)

_REPORT = TypeAdapter(PolicyCapitalReport)


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def _summary(row: PolicyCapitalSnapshot) -> PolicyCapitalSaved:
    return PolicyCapitalSaved(
        id=UUID(row.id),
        title=row.title,
        as_of=_utc(row.as_of),
        mode=cast(Mode, row.mode),
        model_version=row.model_version,
        state=row.state,
        score=row.score,
        fingerprint=row.fingerprint,
        created_at=_utc(row.created_at),
    )


def _detail(row: PolicyCapitalSnapshot) -> PolicyCapitalDetail:
    return PolicyCapitalDetail(
        snapshot=_summary(row),
        packet=PolicyCapitalInput.model_validate(row.packet),
        report=_REPORT.validate_python(row.report),
    )


class PolicyCapitalStudies:
    def __init__(self, db: Session, owner: str) -> None:
        self.db = db
        self.owner = owner

    def list(self, mode: Mode | None, cursor: UUID | None) -> PolicyCapitalPage:
        model = PolicyCapitalSnapshot
        query = select(model).where(model.owner_user_id == self.owner)
        if mode:
            query = query.where(model.mode == mode)
        if cursor:
            before = self.db.scalar(query.where(model.id == str(cursor)))
            if before is None:
                raise ValueError("此观察时段没有对应的截面游标。")
            query = query.where(
                or_(
                    model.as_of < before.as_of,
                    and_(model.as_of == before.as_of, model.id < before.id),
                )
            )
        rows = self.db.scalars(query.order_by(model.as_of.desc(), model.id.desc()).limit(31)).all()
        return PolicyCapitalPage(
            items=tuple(map(_summary, rows[:30])),
            next_cursor=UUID(rows[29].id) if len(rows) > 30 else None,
        )

    def get(self, identifier: UUID) -> PolicyCapitalDetail | None:
        row = self.db.scalar(
            select(PolicyCapitalSnapshot).filter_by(
                id=str(identifier),
                owner_user_id=self.owner,
            )
        )
        return _detail(row) if row else None

    def save(self, payload: PolicyCapitalInput, now: datetime) -> PolicyCapitalDetail:
        if payload.as_of > now:
            raise ValueError("研判截止时间不能晚于当前。")
        raw = payload.model_dump(mode="json")
        digest = content_hash({"engine": VERSION, "packet": raw})
        query = select(PolicyCapitalSnapshot).filter_by(
            owner_user_id=self.owner, fingerprint=digest
        )
        row = self.db.scalar(query)
        if row:
            return _detail(row)
        admission = require_standard_data_admission("policy_capital_evidence_import", db=self.db)
        report = assess_policy_capital(payload.study_packet())
        row = PolicyCapitalSnapshot(
            id=str(uuid4()),
            owner_user_id=self.owner,
            title=payload.title,
            as_of=_utc(payload.as_of),
            mode=payload.mode,
            model_version=report.version,
            state=report.state,
            score=report.score,
            fingerprint=digest,
            created_at=_utc(now),
            packet=raw,
            report=_REPORT.dump_python(report, mode="json"),
        )
        try:
            self.db.add(row)
            record_standard_data_import(self.db, admission, content_hash(raw))
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            existing = self.db.scalar(query)
            if existing is None:
                raise
            row = existing
        return _detail(row)
