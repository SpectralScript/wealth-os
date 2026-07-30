from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_consumers import ConsumerDataRequest
from app.core.config import get_settings
from app.domain.data import AssetKey, DataScope, Purpose, TimeRange, stable_hash
from app.infrastructure.data import (
    AssetReleaseModel,
    DataAssetModel,
    DatasetSnapshotModel,
)
from app.infrastructure.data.consumer_query_port import build_consumer_query_port
from app.models import Instrument

MODEL_CODE = "WEALTHQUANT_STYLE_RISK_V2"
DERIVED_FEATURE_ASSET_KEY = "derived_market_features"


class FactorExposureError(ValueError):
    """因子暴露无法使用正式点时数据可靠计算。"""


@dataclass(frozen=True)
class FactorExposureEvidence:
    id: str
    instrument_id: str
    factor_code: str
    model_code: str
    as_of: date
    exposure: Decimal
    source_hash: str
    snapshot_id: str
    release_id: str
    query_receipt_id: str


def ensure_factor_exposures(
    db: Session,
    *,
    instrument: Instrument,
    as_of: date,
    factor_codes: Iterable[str],
    model_code: str = MODEL_CODE,
    benchmark_instrument: Instrument | None = None,
    owner_user_id: str | None = None,
) -> dict[str, FactorExposureEvidence]:
    del benchmark_instrument, owner_user_id
    normalized_codes = sorted(
        {code.strip().lower() for code in factor_codes if code.strip()}
    )
    if not normalized_codes:
        return {}
    asset = db.scalar(
        select(DataAssetModel).where(
            DataAssetModel.asset_key == DERIVED_FEATURE_ASSET_KEY
        )
    )
    if asset is None:
        raise FactorExposureError("派生特征 DataAsset 不存在。")
    release = db.scalar(
        select(AssetReleaseModel)
        .where(
            AssetReleaseModel.data_asset_id == asset.id,
            AssetReleaseModel.channel == "production",
        )
        .order_by(AssetReleaseModel.generation.desc())
    )
    if release is None:
        raise FactorExposureError("派生特征没有可用的 production Release。")
    snapshot = db.get(DatasetSnapshotModel, release.snapshot_id)
    if snapshot is None or snapshot.degraded:
        raise FactorExposureError("派生特征 production Snapshot 不存在或已降级。")
    request = ConsumerDataRequest(
        input_name="derived_features",
        asset_key=AssetKey(DERIVED_FEATURE_ASSET_KEY),
        snapshot_id=snapshot.id,
        release_id=release.id,
        purpose=Purpose.RISK,
        scope=DataScope(
            time_range=TimeRange(
                start=datetime.combine(
                    as_of - timedelta(days=400), time.min, tzinfo=UTC
                ),
                end=datetime.combine(as_of + timedelta(days=1), time.min, tzinfo=UTC),
            ),
            entity_ids=(instrument.id,),
        ),
        decision_time=datetime.combine(as_of, time.max, tzinfo=UTC),
        semantics={"query_mode": "point_in_time"},
        selected_fields=(
            "instrument_id",
            "feature_date",
            "feature_name",
            "value",
            "upstream_snapshot_hash",
            "calculation_hash",
            "parameters_hash",
            "known_at",
            "ingested_at",
        ),
    )
    try:
        dataset = build_consumer_query_port(
            db, settings=get_settings()
        ).query(request)
    except Exception as exc:
        raise FactorExposureError(f"派生特征统一查询失败：{exc}") from exc
    latest: dict[str, tuple[date, dict[str, object]]] = {}
    for row in dataset.table.to_pylist():
        if str(row["instrument_id"]) != instrument.id:
            raise FactorExposureError("派生特征返回了未请求的永久证券标识。")
        factor_code = str(row["feature_name"]).strip().lower()
        if factor_code not in normalized_codes:
            continue
        feature_date = _as_date(row["feature_date"])
        if feature_date > as_of:
            continue
        current = latest.get(factor_code)
        if current is None or feature_date > current[0]:
            latest[factor_code] = (feature_date, row)
    missing = sorted(set(normalized_codes) - set(latest))
    if missing:
        raise FactorExposureError(
            f"{instrument.market.code}:{instrument.symbol} 缺少 production 派生特征："
            f"{','.join(missing)}。"
        )
    output: dict[str, FactorExposureEvidence] = {}
    for factor_code, (feature_date, row) in latest.items():
        identity = {
            "snapshot_id": snapshot.id,
            "instrument_id": instrument.id,
            "feature_date": feature_date,
            "feature_name": factor_code,
            "value": row["value"],
            "calculation_hash": row["calculation_hash"],
            "parameters_hash": row["parameters_hash"],
        }
        content_hash = stable_hash(identity).value
        output[factor_code] = FactorExposureEvidence(
            id=str(uuid5(NAMESPACE_URL, content_hash)),
            instrument_id=instrument.id,
            factor_code=factor_code,
            model_code=model_code.strip().upper(),
            as_of=feature_date,
            exposure=Decimal(str(row["value"])),
            source_hash=content_hash,
            snapshot_id=snapshot.id,
            release_id=release.id,
            query_receipt_id=dataset.receipt.id,
        )
    return output


def _as_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))
