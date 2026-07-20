from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.models import Instrument, InstrumentIdentifier

DEFAULT_IDENTIFIER_START = date(1900, 1, 1)


def ensure_ticker_identifier(
    db: Session,
    *,
    instrument: Instrument,
    provider_code: str,
    known_at: datetime | None = None,
    ingested_at: datetime | None = None,
) -> InstrumentIdentifier:
    valid_from = instrument.listed_on or DEFAULT_IDENTIFIER_START
    existing = db.scalar(
        select(InstrumentIdentifier).where(
            InstrumentIdentifier.instrument_id == instrument.id,
            InstrumentIdentifier.identifier_type == "ticker",
            InstrumentIdentifier.value == instrument.symbol,
            InstrumentIdentifier.provider_code == provider_code,
            InstrumentIdentifier.valid_from == valid_from,
        )
    )
    if existing is not None:
        existing.valid_to = instrument.delisted_on
        existing.is_primary = instrument.delisted_on is None
        db.flush()
        return existing

    current = db.scalar(
        select(InstrumentIdentifier)
        .where(
            InstrumentIdentifier.instrument_id == instrument.id,
            InstrumentIdentifier.identifier_type == "ticker",
            InstrumentIdentifier.value == instrument.symbol,
            InstrumentIdentifier.provider_code == provider_code,
            InstrumentIdentifier.is_primary.is_(True),
            InstrumentIdentifier.valid_to.is_(None),
        )
        .order_by(InstrumentIdentifier.valid_from.desc())
        .limit(1)
    )
    if current is not None:
        if current.valid_from == DEFAULT_IDENTIFIER_START and instrument.listed_on is not None:
            current.valid_from = instrument.listed_on
        current.valid_to = instrument.delisted_on
        current.is_primary = instrument.delisted_on is None
        db.flush()
        return current

    observed_at = known_at or now_china()
    identifier = InstrumentIdentifier(
        instrument=instrument,
        identifier_type="ticker",
        value=instrument.symbol,
        provider_code=provider_code,
        valid_from=valid_from,
        valid_to=instrument.delisted_on,
        known_at=observed_at,
        ingested_at=ingested_at or observed_at,
        is_primary=instrument.delisted_on is None,
        identifier_metadata={"exchange": instrument.exchange.code},
    )
    db.add(identifier)
    db.flush()
    return identifier


def change_instrument_ticker(
    db: Session,
    *,
    instrument: Instrument,
    new_symbol: str,
    effective_from: date,
    provider_code: str,
    known_at: datetime,
    ingested_at: datetime | None = None,
    metadata: dict[str, object] | None = None,
) -> InstrumentIdentifier:
    normalized_symbol = new_symbol.strip().upper()
    if not normalized_symbol:
        raise ValueError("证券代码不能为空。")

    active_identifiers = list(
        db.scalars(
            select(InstrumentIdentifier).where(
                InstrumentIdentifier.instrument_id == instrument.id,
                InstrumentIdentifier.identifier_type == "ticker",
                InstrumentIdentifier.is_primary.is_(True),
                InstrumentIdentifier.valid_from < effective_from,
                (
                    InstrumentIdentifier.valid_to.is_(None)
                    | (InstrumentIdentifier.valid_to >= effective_from)
                ),
            )
        )
    )
    for identifier in active_identifiers:
        identifier.valid_to = effective_from - timedelta(days=1)
        identifier.is_primary = False

    existing = db.scalar(
        select(InstrumentIdentifier).where(
            InstrumentIdentifier.instrument_id == instrument.id,
            InstrumentIdentifier.identifier_type == "ticker",
            InstrumentIdentifier.value == normalized_symbol,
            InstrumentIdentifier.provider_code == provider_code,
            InstrumentIdentifier.valid_from == effective_from,
        )
    )
    if existing is None:
        existing = InstrumentIdentifier(
            instrument=instrument,
            identifier_type="ticker",
            value=normalized_symbol,
            provider_code=provider_code,
            valid_from=effective_from,
            valid_to=None,
            known_at=known_at,
            ingested_at=ingested_at or now_china(),
            is_primary=True,
            identifier_metadata={
                "previous_symbol": instrument.symbol,
                **(metadata or {}),
            },
        )
        db.add(existing)
    else:
        existing.is_primary = True
        existing.valid_to = None
        existing.identifier_metadata = {
            **existing.identifier_metadata,
            **(metadata or {}),
        }
    instrument.symbol = normalized_symbol
    db.flush()
    return existing
