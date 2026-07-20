from datetime import date, datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ
from app.models import InstrumentClassification


def get_instrument_classification_as_of(
    db: Session,
    *,
    instrument_id: str,
    scheme: str,
    level: int,
    as_of: date,
) -> InstrumentClassification | None:
    knowledge_cutoff = datetime.combine(as_of, time.max, tzinfo=CHINA_TZ)
    return db.scalar(
        select(InstrumentClassification)
        .where(
            InstrumentClassification.instrument_id == instrument_id,
            InstrumentClassification.scheme == scheme.strip().upper(),
            InstrumentClassification.level == level,
            InstrumentClassification.valid_from <= as_of,
            (
                InstrumentClassification.valid_to.is_(None)
                | (InstrumentClassification.valid_to >= as_of)
            ),
            InstrumentClassification.known_at <= knowledge_cutoff,
        )
        .order_by(
            InstrumentClassification.known_at.desc(),
            InstrumentClassification.ingested_at.desc(),
            InstrumentClassification.id.desc(),
        )
    )
