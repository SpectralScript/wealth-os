"""沿用证券主键和历史分类来源，投影可核验的研究对象关系。"""

from datetime import UTC, date, datetime, time
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.application.program_runs import ExecutionNotFoundError
from app.core.time import CHINA_TZ, now_china
from app.domain.financial_objects import (
    FinancialMembershipRead,
    InstrumentResearchIdentity,
    financial_object,
    instrument_kind,
)
from app.models.market import Instrument, InstrumentClassification


def instrument_research_identity(
    db: Session, identifier: UUID, *, as_of: date | None, known_at: datetime | None
) -> InstrumentResearchIdentity:
    now = now_china()
    day = as_of or now.date()
    if day > now.date() or (known_at is not None and (known_at.tzinfo is None or known_at > now)):
        raise ValueError("请选择当前或历史日期及有效的可知时点。")
    cutoff = (known_at or min(now, datetime.combine(day, time.max, CHINA_TZ))).astimezone(UTC)
    instrument = db.scalar(
        select(Instrument)
        .where(Instrument.id == str(identifier))
        .options(selectinload(Instrument.market))
    )
    if instrument is None or instrument.listed_on is not None and instrument.listed_on > day:
        raise ExecutionNotFoundError("未找到与观察时点相符的证券。")
    cls = InstrumentClassification
    ranked = (
        select(
            cls.id,
            func.row_number()
            .over(
                partition_by=(cls.scheme, cls.level),
                order_by=(cls.known_at.desc(), cls.ingested_at.desc(), cls.id.desc()),
            )
            .label("rank"),
        )
        .where(
            cls.instrument_id == instrument.id,
            cls.valid_from <= day,
            or_(cls.valid_to.is_(None), cls.valid_to >= day),
            cls.known_at <= cutoff,
        )
        .subquery()
    )
    rows = db.scalars(
        select(cls)
        .join(ranked, and_(ranked.c.id == cls.id, ranked.c.rank == 1))
        .order_by(cls.scheme, cls.level)
    )
    return InstrumentResearchIdentity(
        instrument_id=identifier,
        object=financial_object(
            instrument_kind(instrument.instrument_type),
            instrument.market.code,
            instrument.symbol,
            instrument.name,
        ),
        as_of=day,
        known_at=cutoff,
        memberships=tuple(
            FinancialMembershipRead(
                object=financial_object("industry", row.scheme, row.code, row.name),
                level=row.level,
                scheme_version=row.scheme_version,
                valid_from=row.valid_from,
                valid_to=row.valid_to,
                known_at=row.known_at.replace(tzinfo=UTC)
                if row.known_at.tzinfo is None
                else row.known_at,
                ingested_at=row.ingested_at.replace(tzinfo=UTC)
                if row.ingested_at.tzinfo is None
                else row.ingested_at,
                provider=row.provider_code,
                evidence_id=UUID(row.id),
                source_hash=row.source_hash,
            )
            for row in rows
        ),
    )
