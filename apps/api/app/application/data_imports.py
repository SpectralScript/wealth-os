from typing import Literal, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import EtfHoldingSnapshot, GicsClassificationImport, Instrument
from app.schemas.datahub import (
    EtfHoldingSnapshotImportRequest,
    EtfHoldingSnapshotRead,
    GicsClassificationImportRead,
    GicsClassificationImportRequest,
)
from app.services.etf_holdings import (
    EtfHoldingImportError,
    import_etf_holding_snapshot,
)
from app.services.gics_classifications import (
    GicsClassificationImportError,
    import_gics_classifications,
)


class EtfHoldingSnapshotInstrumentNotFoundError(LookupError):
    """ETF 持仓快照引用的证券主数据不存在。"""


def query_etf_holding_snapshots(
    db: Session,
    *,
    limit: int,
) -> list[EtfHoldingSnapshotRead]:
    snapshots = list(
        db.scalars(
            select(EtfHoldingSnapshot)
            .order_by(EtfHoldingSnapshot.created_at.desc())
            .limit(limit)
        )
    )
    return [build_etf_holding_snapshot_read(db, snapshot=item) for item in snapshots]


def import_etf_holding_snapshot_use_case(
    db: Session,
    *,
    imported_by_user_id: str,
    payload: EtfHoldingSnapshotImportRequest,
) -> EtfHoldingSnapshotRead:
    result = import_etf_holding_snapshot(
        db,
        imported_by_user_id=imported_by_user_id,
        payload=payload,
    )
    db.commit()
    db.refresh(result)
    return build_etf_holding_snapshot_read(db, snapshot=result)


def build_etf_holding_snapshot_read(
    db: Session,
    *,
    snapshot: EtfHoldingSnapshot,
) -> EtfHoldingSnapshotRead:
    instrument = db.get(Instrument, snapshot.etf_instrument_id)
    if instrument is None:
        raise EtfHoldingSnapshotInstrumentNotFoundError(snapshot.etf_instrument_id)
    return EtfHoldingSnapshotRead(
        id=snapshot.id,
        imported_by_user_id=snapshot.imported_by_user_id,
        etf_instrument_id=snapshot.etf_instrument_id,
        etf_market=instrument.market.code,
        etf_symbol=instrument.symbol,
        etf_name=instrument.name,
        provider_code=snapshot.provider_code,
        source_type=cast(
            Literal[
                "daily_portfolio_holdings",
                "periodic_portfolio_report",
                "creation_redemption_basket",
            ],
            snapshot.source_type,
        ),
        source_reference=snapshot.source_reference,
        source_document_id=snapshot.source_document_id,
        source_file_name=snapshot.source_file_name,
        file_hash=snapshot.file_hash,
        as_of=snapshot.as_of,
        published_at=snapshot.published_at,
        status=cast(Literal["completed", "rejected"], snapshot.status),
        row_count=snapshot.row_count,
        resolved_component_count=snapshot.resolved_component_count,
        total_weight=snapshot.total_weight,
        resolved_weight_coverage=snapshot.resolved_weight_coverage,
        lookthrough_eligible=snapshot.lookthrough_eligible,
        findings=snapshot.findings,
        created_at=snapshot.created_at,
    )


def query_gics_imports(
    db: Session,
    *,
    limit: int,
) -> list[GicsClassificationImportRead]:
    imports = list(
        db.scalars(
            select(GicsClassificationImport)
            .order_by(GicsClassificationImport.created_at.desc())
            .limit(limit)
        )
    )
    return [GicsClassificationImportRead.model_validate(item) for item in imports]


def import_gics_classifications_use_case(
    db: Session,
    *,
    imported_by_user_id: str,
    payload: GicsClassificationImportRequest,
) -> GicsClassificationImportRead:
    result = import_gics_classifications(
        db,
        imported_by_user_id=imported_by_user_id,
        payload=payload,
    )
    db.commit()
    db.refresh(result)
    return GicsClassificationImportRead.model_validate(result)


__all__ = [
    "EtfHoldingImportError",
    "EtfHoldingSnapshotInstrumentNotFoundError",
    "GicsClassificationImportError",
    "import_etf_holding_snapshot_use_case",
    "import_gics_classifications_use_case",
    "query_etf_holding_snapshots",
    "query_gics_imports",
]
