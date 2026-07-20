from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import statistics
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.artifacts import ObjectStorage, ObjectStorageError, build_object_storage
from app.core.config import Settings
from app.core.time import now_china
from app.models import (
    DataProviderRecord,
    FactorExposureRecord,
    FactorModelRelease,
    Instrument,
    ResearchRun,
    RunArtifact,
)
from app.risk.factor_model import (
    FACTOR_COVARIANCE_MODEL_VERSION,
    FACTOR_RETURN_MODEL_VERSION,
    FactorCrossSection,
    FactorRiskModelError,
    FactorRiskModelResult,
    estimate_factor_risk_model,
)
from app.services.auth import write_audit

ARTIFACT_CONTRACT = "wealthquant.factor-exposures.v1"
RECORD_CONTRACT = "wealthquant.factor-exposure-record.v1"
PROVIDER_CODE = "wealthquant_research_factor"
MINIMUM_CROSS_SECTION_SIZE = 3


class FactorModelReleaseError(ValueError):
    """研究因子制品不能安全发布为正式模型。"""


@dataclass(frozen=True)
class NormalizedFactorRecord:
    exposure_date: date
    instrument_id: str
    market: str
    symbol: str
    factor_code: str
    factor_name: str
    factor_formula: str
    exposure: Decimal
    observation_count: int
    forward_return: Decimal | None
    forward_return_date: date | None
    forward_return_status: str
    forward_return_lineage: dict[str, object]
    regression_weight: Decimal | None
    regression_weight_scheme: str | None
    regression_weight_status: str
    regression_weight_lineage: dict[str, object]
    industry_code: str | None
    industry_name: str | None
    industry_classification_scheme: str | None
    industry_classification_level: int | None
    industry_classification_record_id: str | None
    industry_classification_source_hash: str | None
    industry_classification_status: str
    categorical_controls: dict[str, dict[str, object]]


@dataclass(frozen=True)
class PreparedFactorCrossSection:
    exposure_date: date
    return_date: date
    exposures: dict[str, dict[str, float]]
    forward_returns: dict[str, float]
    regression_weights: dict[str, float]
    weight_schemes: set[str]
    control_groups: dict[str, dict[str, str]]
    control_schemes: dict[str, set[str]]


def publish_factor_model_release(
    db: Session,
    *,
    research_run: ResearchRun,
    owner_user_id: str,
    name: str,
    version: str,
    as_of: date | None,
    settings: Settings,
    storage: ObjectStorage | None = None,
) -> FactorModelRelease:
    if research_run.owner_user_id != owner_user_id:
        raise FactorModelReleaseError("未找到该研究运行。")
    if research_run.review_status != "approved":
        raise FactorModelReleaseError("只有已批准的研究运行才能发布正式因子模型。")
    if research_run.quality_status not in {"ready", "review"}:
        raise FactorModelReleaseError("研究质量门禁存在阻断项，不能发布正式因子模型。")
    normalized_name = name.strip()
    normalized_version = version.strip()
    if not normalized_name:
        raise FactorModelReleaseError("因子模型名称不能为空。")
    if len(normalized_name) > 160:
        raise FactorModelReleaseError("因子模型名称不能超过 160 个字符。")
    if not normalized_version:
        raise FactorModelReleaseError("因子模型版本不能为空。")
    if len(normalized_version) > 80:
        raise FactorModelReleaseError("因子模型版本不能超过 80 个字符。")

    artifact = next(
        (item for item in research_run.artifacts if item.kind == "factor_exposures"),
        None,
    )
    if artifact is None:
        raise FactorModelReleaseError(
            "研究运行没有 factor_exposures 制品；请使用 record_factor() 输出横截面载荷。"
        )
    payload = _load_artifact_payload(
        artifact,
        settings=settings,
        storage=storage,
    )
    selected_as_of, history = _normalize_artifact_history(payload, as_of=as_of)
    records = history[selected_as_of]
    factor_definitions = _validate_factor_history(history)
    factor_risk_result, factor_risk_findings = _build_factor_risk_model(history)
    factor_risk_status = "ready" if factor_risk_result is not None else "insufficient"
    factor_risk_payload = {
        "return_model_version": FACTOR_RETURN_MODEL_VERSION,
        "covariance_model_version": FACTOR_COVARIANCE_MODEL_VERSION,
        "observation_count": (
            factor_risk_result.observation_count if factor_risk_result is not None else 0
        ),
        "returns": (
            _serialize_factor_returns(factor_risk_result) if factor_risk_result is not None else []
        ),
        "annualized_expected_returns": (
            factor_risk_result.annualized_expected_returns if factor_risk_result is not None else {}
        ),
        "annualized_factor_volatility": (
            factor_risk_result.annualized_volatility if factor_risk_result is not None else {}
        ),
        "covariance": (factor_risk_result.covariance if factor_risk_result is not None else {}),
        "correlation": (factor_risk_result.correlation if factor_risk_result is not None else {}),
        "regression_weight_scheme": (
            factor_risk_result.regression_weight_scheme if factor_risk_result is not None else None
        ),
        "categorical_control_statuses": (
            factor_risk_result.categorical_control_statuses
            if factor_risk_result is not None
            else {}
        ),
        "categorical_control_schemes": (
            factor_risk_result.categorical_control_schemes if factor_risk_result is not None else {}
        ),
        "industry_control_status": (
            factor_risk_result.industry_control_status
            if factor_risk_result is not None
            else "insufficient"
        ),
        "industry_classification_scheme": (
            factor_risk_result.industry_classification_scheme
            if factor_risk_result is not None
            else None
        ),
        "specific_risk_model_version": (
            factor_risk_result.specific_risk_model_version
            if factor_risk_result is not None
            else None
        ),
        "specific_risk_status": (
            factor_risk_result.specific_risk_status
            if factor_risk_result is not None
            else "insufficient"
        ),
        "annualized_specific_volatility": (
            factor_risk_result.annualized_specific_volatility
            if factor_risk_result is not None
            else {}
        ),
        "specific_risk_observation_counts": (
            factor_risk_result.specific_risk_observation_counts
            if factor_risk_result is not None
            else {}
        ),
    }
    all_records = [item for exposure_date in sorted(history) for item in history[exposure_date]]
    normalized_payload = {
        "contract": ARTIFACT_CONTRACT,
        "research_run_id": research_run.id,
        "research_result_hash": research_run.result_hash,
        "artifact_id": artifact.id,
        "artifact_sha256": artifact.sha256,
        "name": normalized_name,
        "version": normalized_version,
        "as_of": selected_as_of.isoformat(),
        "normalization": "zscore",
        "factor_definitions": factor_definitions,
        "factor_risk_status": factor_risk_status,
        "factor_risk_findings": factor_risk_findings,
        "factor_risk_model": factor_risk_payload,
        "records": [
            {
                "exposure_date": item.exposure_date.isoformat(),
                "instrument_id": item.instrument_id,
                "market": item.market,
                "symbol": item.symbol,
                "factor_code": item.factor_code,
                "exposure": str(item.exposure),
                "observation_count": item.observation_count,
                "forward_return": (
                    str(item.forward_return) if item.forward_return is not None else None
                ),
                "forward_return_date": (
                    item.forward_return_date.isoformat()
                    if item.forward_return_date is not None
                    else None
                ),
                "forward_return_status": item.forward_return_status,
                "forward_return_lineage": item.forward_return_lineage,
                "regression_weight": (
                    str(item.regression_weight) if item.regression_weight is not None else None
                ),
                "regression_weight_scheme": item.regression_weight_scheme,
                "regression_weight_status": item.regression_weight_status,
                "regression_weight_lineage": item.regression_weight_lineage,
                "industry_code": item.industry_code,
                "industry_name": item.industry_name,
                "industry_classification_scheme": (item.industry_classification_scheme),
                "industry_classification_level": (item.industry_classification_level),
                "industry_classification_record_id": (item.industry_classification_record_id),
                "industry_classification_source_hash": (item.industry_classification_source_hash),
                "industry_classification_status": (item.industry_classification_status),
                "categorical_controls": item.categorical_controls,
            }
            for item in sorted(
                all_records,
                key=lambda value: (
                    value.exposure_date,
                    value.factor_code,
                    value.instrument_id,
                ),
            )
        ],
        "review_version": research_run.review_version,
        "reviewed_at": (
            research_run.reviewed_at.isoformat() if research_run.reviewed_at is not None else None
        ),
    }
    source_hash = _canonical_hash(normalized_payload)
    existing_for_run = db.scalar(
        select(FactorModelRelease).where(
            FactorModelRelease.research_run_id == research_run.id,
            FactorModelRelease.as_of == selected_as_of,
        )
    )
    if existing_for_run is not None:
        if existing_for_run.source_hash == source_hash:
            return existing_for_run
        raise FactorModelReleaseError(
            "该研究运行和载荷日期已经发布；正式版本不可改名或覆盖，请生成新的研究运行后再发布。"
        )
    existing = db.scalar(
        select(FactorModelRelease).where(
            FactorModelRelease.owner_user_id == owner_user_id,
            FactorModelRelease.source_hash == source_hash,
        )
    )
    if existing is not None:
        return existing

    instrument_ids = {item.instrument_id for item in all_records}
    instruments = {
        instrument.id: instrument
        for instrument in db.scalars(
            select(Instrument)
            .options(selectinload(Instrument.market))
            .where(Instrument.id.in_(instrument_ids))
        )
    }
    missing_instruments = sorted(instrument_ids - set(instruments))
    if missing_instruments:
        raise FactorModelReleaseError(
            f"因子制品包含不存在的永久证券身份：{','.join(missing_instruments)}。"
        )
    for item in all_records:
        instrument = instruments[item.instrument_id]
        if instrument.market.code != item.market or instrument.symbol != item.symbol:
            raise FactorModelReleaseError(f"证券身份与市场代码不一致：{item.instrument_id}。")

    published_at = now_china()
    model_code = f"WQ_RESEARCH_{selected_as_of:%Y%m%d}_{source_hash[:12].upper()}"
    release = FactorModelRelease(
        owner_user_id=owner_user_id,
        research_run=research_run,
        artifact=artifact,
        model_code=model_code,
        name=normalized_name,
        version=normalized_version,
        status="published",
        as_of=selected_as_of,
        known_at=published_at,
        normalization="zscore",
        factor_definitions=factor_definitions,
        history_start=min(history),
        exposure_date_count=len(history),
        universe_size=len({item.instrument_id for item in records}),
        factor_risk_status=factor_risk_status,
        factor_return_model_version=FACTOR_RETURN_MODEL_VERSION,
        factor_covariance_model_version=FACTOR_COVARIANCE_MODEL_VERSION,
        factor_return_observation_count=(
            factor_risk_result.observation_count if factor_risk_result is not None else 0
        ),
        factor_returns=(
            _serialize_factor_returns(factor_risk_result) if factor_risk_result is not None else []
        ),
        annualized_expected_returns=(
            factor_risk_result.annualized_expected_returns if factor_risk_result is not None else {}
        ),
        annualized_factor_volatility=(
            factor_risk_result.annualized_volatility if factor_risk_result is not None else {}
        ),
        factor_covariance=(factor_risk_result.covariance if factor_risk_result is not None else {}),
        factor_correlation=(
            factor_risk_result.correlation if factor_risk_result is not None else {}
        ),
        regression_weight_scheme=(
            factor_risk_result.regression_weight_scheme if factor_risk_result is not None else None
        ),
        categorical_control_statuses=(
            factor_risk_result.categorical_control_statuses
            if factor_risk_result is not None
            else {}
        ),
        categorical_control_schemes=(
            factor_risk_result.categorical_control_schemes if factor_risk_result is not None else {}
        ),
        industry_control_status=(
            factor_risk_result.industry_control_status
            if factor_risk_result is not None
            else "insufficient"
        ),
        industry_classification_scheme=(
            factor_risk_result.industry_classification_scheme
            if factor_risk_result is not None
            else None
        ),
        specific_risk_model_version=(
            factor_risk_result.specific_risk_model_version
            if factor_risk_result is not None
            else None
        ),
        specific_risk_status=(
            factor_risk_result.specific_risk_status
            if factor_risk_result is not None
            else "insufficient"
        ),
        annualized_specific_volatility=(
            factor_risk_result.annualized_specific_volatility
            if factor_risk_result is not None
            else {}
        ),
        specific_risk_observation_counts=(
            factor_risk_result.specific_risk_observation_counts
            if factor_risk_result is not None
            else {}
        ),
        factor_risk_findings=factor_risk_findings,
        source_hash=source_hash,
        published_at=published_at,
    )
    db.add(release)
    db.flush()
    provider = _ensure_provider(db)
    for item in all_records:
        row_payload = {
            "release_source_hash": source_hash,
            "instrument_id": item.instrument_id,
            "exposure_date": item.exposure_date.isoformat(),
            "factor_code": item.factor_code,
            "exposure": str(item.exposure),
            "observation_count": item.observation_count,
        }
        db.add(
            FactorExposureRecord(
                provider=provider,
                factor_model_release=release,
                instrument=instruments[item.instrument_id],
                factor_code=item.factor_code,
                model_code=model_code,
                as_of=item.exposure_date,
                exposure=item.exposure,
                observation_count=item.observation_count,
                source_hash=_canonical_hash(row_payload),
                known_at=published_at,
                ingested_at=published_at,
                data_lineage={
                    "contract": ARTIFACT_CONTRACT,
                    "normalization": "zscore",
                    "research_run_id": research_run.id,
                    "research_review_version": research_run.review_version,
                    "research_result_hash": research_run.result_hash,
                    "artifact_id": artifact.id,
                    "artifact_sha256": artifact.sha256,
                    "factor_model_release_id": release.id,
                    "factor_model_release_hash": source_hash,
                    "factor_name": item.factor_name,
                    "factor_formula": item.factor_formula,
                    "forward_return": (
                        str(item.forward_return) if item.forward_return is not None else None
                    ),
                    "forward_return_date": (
                        item.forward_return_date.isoformat()
                        if item.forward_return_date is not None
                        else None
                    ),
                    "forward_return_status": item.forward_return_status,
                    "forward_return_lineage": item.forward_return_lineage,
                    "regression_weight": (
                        str(item.regression_weight) if item.regression_weight is not None else None
                    ),
                    "regression_weight_scheme": item.regression_weight_scheme,
                    "regression_weight_status": item.regression_weight_status,
                    "regression_weight_lineage": (item.regression_weight_lineage),
                    "industry_code": item.industry_code,
                    "industry_name": item.industry_name,
                    "industry_classification_scheme": (item.industry_classification_scheme),
                    "industry_classification_level": (item.industry_classification_level),
                    "industry_classification_record_id": (item.industry_classification_record_id),
                    "industry_classification_source_hash": (
                        item.industry_classification_source_hash
                    ),
                    "industry_classification_status": (item.industry_classification_status),
                    "categorical_controls": item.categorical_controls,
                    "market": item.market,
                    "symbol": item.symbol,
                },
            )
        )
    write_audit(
        db,
        action="research.factor_model_publish",
        entity_type="factor_model_release",
        entity_id=release.id,
        user_id=owner_user_id,
        message="研究因子模型已发布。",
        details={
            "research_run_id": research_run.id,
            "artifact_id": artifact.id,
            "model_code": model_code,
            "as_of": selected_as_of.isoformat(),
            "factor_codes": [str(item["code"]) for item in factor_definitions],
            "universe_size": release.universe_size,
            "history_start": release.history_start.isoformat(),
            "exposure_date_count": release.exposure_date_count,
            "factor_risk_status": release.factor_risk_status,
            "factor_return_observation_count": (release.factor_return_observation_count),
            "regression_weight_scheme": release.regression_weight_scheme,
            "categorical_control_statuses": (release.categorical_control_statuses),
            "industry_control_status": release.industry_control_status,
            "specific_risk_status": release.specific_risk_status,
            "source_hash": source_hash,
        },
    )
    db.flush()
    return release


def list_factor_model_releases(
    db: Session,
    *,
    owner_user_id: str,
) -> list[FactorModelRelease]:
    return list(
        db.scalars(
            select(FactorModelRelease)
            .where(
                FactorModelRelease.owner_user_id == owner_user_id,
                FactorModelRelease.status == "published",
            )
            .order_by(
                FactorModelRelease.as_of.desc(),
                FactorModelRelease.published_at.desc(),
            )
        )
    )


def get_factor_model_release_by_code(
    db: Session,
    *,
    owner_user_id: str,
    model_code: str,
) -> FactorModelRelease | None:
    return db.scalar(
        select(FactorModelRelease).where(
            FactorModelRelease.owner_user_id == owner_user_id,
            FactorModelRelease.model_code == model_code,
            FactorModelRelease.status == "published",
        )
    )


def _load_artifact_payload(
    artifact: RunArtifact,
    *,
    settings: Settings,
    storage: ObjectStorage | None,
) -> dict[str, Any]:
    object_storage = storage or build_object_storage(settings)
    try:
        content = object_storage.get_bytes(
            object_key=artifact.object_key,
            max_bytes=settings.artifact_download_limit_bytes,
            expected_sha256=artifact.sha256,
        )
        if artifact.content_encoding == "gzip":
            content = gzip.decompress(content)
        value = json.loads(content)
    except (ObjectStorageError, OSError, json.JSONDecodeError) as exc:
        raise FactorModelReleaseError(f"读取因子制品失败：{exc}") from None
    if not isinstance(value, dict):
        raise FactorModelReleaseError("因子制品根节点必须是对象。")
    if (
        value.get("schema_version") != 1
        or value.get("contract") != ARTIFACT_CONTRACT
        or value.get("normalization") != "zscore"
    ):
        raise FactorModelReleaseError("因子制品契约或标准化口径不受支持。")
    return value


def _normalize_artifact_history(
    payload: dict[str, Any],
    *,
    as_of: date | None,
) -> tuple[date, dict[date, list[NormalizedFactorRecord]]]:
    raw_records = payload.get("records")
    if not isinstance(raw_records, list) or not raw_records:
        raise FactorModelReleaseError("因子制品没有可发布记录。")
    available_dates: set[date] = set()
    for item in raw_records:
        if not isinstance(item, dict):
            continue
        try:
            available_dates.add(date.fromisoformat(str(item["trade_date"])))
        except (KeyError, ValueError):
            continue
    if not available_dates:
        raise FactorModelReleaseError("因子制品没有有效 as_of 日期。")
    selected_as_of = as_of or max(available_dates)
    if selected_as_of not in available_dates:
        raise FactorModelReleaseError(f"因子制品不包含 {selected_as_of.isoformat()} 的载荷。")

    history: dict[date, list[NormalizedFactorRecord]] = {}
    seen: set[tuple[date, str, str]] = set()
    for item in raw_records:
        if not isinstance(item, dict):
            continue
        try:
            exposure_date = date.fromisoformat(str(item["trade_date"]))
        except (KeyError, ValueError):
            raise FactorModelReleaseError("因子制品记录缺少有效 trade_date。") from None
        if exposure_date > selected_as_of:
            continue
        values = item.get("values")
        if not isinstance(values, dict):
            raise FactorModelReleaseError("因子制品记录缺少 values。")
        if (
            values.get("record_type") != "factor_exposure"
            or values.get("contract") != RECORD_CONTRACT
        ):
            raise FactorModelReleaseError("因子制品记录契约无效。")
        try:
            instrument_id = str(values["instrument_id"]).strip()
            market = str(values["market"]).strip().upper()
            symbol = str(values["symbol"]).strip()
            factor_code = str(values["factor_code"]).strip().lower()
            factor_name = str(values["factor_name"]).strip()
            factor_formula = str(values["factor_formula"]).strip()
            exposure = Decimal(str(values["exposure"]))
            observation_count = int(values["observation_count"])
        except (KeyError, ValueError, TypeError):
            raise FactorModelReleaseError("因子制品记录字段无效。") from None
        forward_return_status = str(values.get("forward_return_status", "unavailable")).strip()
        forward_return: Decimal | None = None
        forward_return_date: date | None = None
        forward_return_lineage = values.get("forward_return_lineage", {})
        if not isinstance(forward_return_lineage, dict):
            raise FactorModelReleaseError("因子收益标签血缘必须是对象。")
        if forward_return_status == "ready":
            try:
                forward_return = Decimal(str(values["forward_return"]))
                forward_return_date = date.fromisoformat(str(values["forward_return_date"]))
            except (KeyError, ValueError):
                raise FactorModelReleaseError("已就绪因子收益标签字段无效。") from None
            if values.get("forward_return_horizon") != "next-session-close-to-close":
                raise FactorModelReleaseError("因子收益标签持有期不受支持。")
            if not forward_return.is_finite() or abs(forward_return) > Decimal("2"):
                raise FactorModelReleaseError("因子下一交易日收益必须是有限合理数值。")
            if forward_return_date <= exposure_date:
                raise FactorModelReleaseError("因子收益日期必须晚于载荷日期。")
        regression_weight_status = str(
            values.get("regression_weight_status", "unavailable")
        ).strip()
        regression_weight: Decimal | None = None
        regression_weight_scheme: str | None = None
        regression_weight_lineage = values.get("regression_weight_lineage", {})
        if not isinstance(regression_weight_lineage, dict):
            raise FactorModelReleaseError("截面回归权重血缘必须是对象。")
        if regression_weight_status == "ready":
            try:
                regression_weight = Decimal(str(values["regression_weight"]))
                regression_weight_scheme = str(values["regression_weight_scheme"]).strip()
            except (KeyError, ValueError):
                raise FactorModelReleaseError("已就绪截面回归权重字段无效。") from None
            if (
                not regression_weight.is_finite()
                or regression_weight <= Decimal("0")
                or not regression_weight_scheme
            ):
                raise FactorModelReleaseError("截面回归权重必须是有限正数并声明口径。")
        industry_classification_status = str(
            values.get("industry_classification_status", "unavailable")
        ).strip()
        industry_code: str | None = None
        industry_name: str | None = None
        industry_classification_scheme: str | None = None
        industry_classification_level: int | None = None
        industry_classification_record_id: str | None = None
        industry_classification_source_hash: str | None = None
        if industry_classification_status in {"ready", "external_review"}:
            try:
                industry_code = str(values["industry_code"]).strip()
                industry_name = str(values["industry_name"]).strip()
                industry_classification_scheme = (
                    str(values["industry_classification_scheme"]).strip().upper()
                )
                industry_classification_level = int(values["industry_classification_level"])
                industry_classification_record_id = (
                    str(values["industry_classification_record_id"]).strip()
                    if values.get("industry_classification_record_id")
                    else None
                )
                industry_classification_source_hash = str(
                    values["industry_classification_source_hash"]
                ).strip()
            except (KeyError, ValueError, TypeError):
                raise FactorModelReleaseError("已就绪行业分类字段无效。") from None
            if (
                not industry_code
                or not industry_name
                or not industry_classification_scheme
                or industry_classification_level < 1
                or len(industry_classification_source_hash) != 64
            ):
                raise FactorModelReleaseError("行业分类必须声明代码、名称、体系、层级和来源哈希。")
        categorical_controls = _normalize_categorical_controls(
            values.get("categorical_controls", {})
        )
        if values.get("normalization") != "zscore":
            raise FactorModelReleaseError("所有因子记录必须使用 zscore 标准化。")
        if not instrument_id or not market or not symbol:
            raise FactorModelReleaseError("因子记录缺少永久身份、市场或证券代码。")
        if re.fullmatch(r"[a-z][a-z0-9_]{1,63}", factor_code) is None:
            raise FactorModelReleaseError(f"因子代码无效：{factor_code}。")
        if not factor_name or len(factor_name) > 160:
            raise FactorModelReleaseError(f"因子 {factor_code} 名称无效。")
        if not factor_formula or len(factor_formula) > 2000:
            raise FactorModelReleaseError(f"因子 {factor_code} 公式无效。")
        if not exposure.is_finite() or abs(exposure) > Decimal("10"):
            raise FactorModelReleaseError(
                f"因子 {factor_code} 载荷必须是绝对值不超过 10 的有限数值。"
            )
        if observation_count < 1:
            raise FactorModelReleaseError(f"因子 {factor_code} 观测数必须大于 0。")
        identity = (exposure_date, instrument_id, factor_code)
        if identity in seen:
            raise FactorModelReleaseError(
                "因子制品存在重复证券载荷："
                f"{exposure_date.isoformat()}/{instrument_id}/{factor_code}。"
            )
        seen.add(identity)
        history.setdefault(exposure_date, []).append(
            NormalizedFactorRecord(
                exposure_date=exposure_date,
                instrument_id=instrument_id,
                market=market,
                symbol=symbol,
                factor_code=factor_code,
                factor_name=factor_name,
                factor_formula=factor_formula,
                exposure=exposure,
                observation_count=observation_count,
                forward_return=forward_return,
                forward_return_date=forward_return_date,
                forward_return_status=forward_return_status,
                forward_return_lineage={
                    str(key): value for key, value in forward_return_lineage.items()
                },
                regression_weight=regression_weight,
                regression_weight_scheme=regression_weight_scheme,
                regression_weight_status=regression_weight_status,
                regression_weight_lineage={
                    str(key): value for key, value in regression_weight_lineage.items()
                },
                industry_code=industry_code,
                industry_name=industry_name,
                industry_classification_scheme=(industry_classification_scheme),
                industry_classification_level=(industry_classification_level),
                industry_classification_record_id=(industry_classification_record_id),
                industry_classification_source_hash=(industry_classification_source_hash),
                industry_classification_status=(industry_classification_status),
                categorical_controls=categorical_controls,
            )
        )
    if selected_as_of not in history:
        raise FactorModelReleaseError("所选日期没有可发布的因子载荷。")
    return selected_as_of, history


def _normalize_categorical_controls(
    value: object,
) -> dict[str, dict[str, object]]:
    if not isinstance(value, dict):
        raise FactorModelReleaseError("分类控制证据必须是对象。")
    controls: dict[str, dict[str, object]] = {}
    for raw_code, raw_control in value.items():
        code = str(raw_code).strip().lower()
        if re.fullmatch(r"[a-z][a-z0-9_]{1,63}", code) is None:
            raise FactorModelReleaseError(f"分类控制代码无效：{code}。")
        if not isinstance(raw_control, dict):
            raise FactorModelReleaseError(f"分类控制 {code} 的证据必须是对象。")
        status = str(raw_control.get("status", "unavailable")).strip()
        if status not in {"ready", "external_review", "unavailable"}:
            raise FactorModelReleaseError(f"分类控制 {code} 的状态无效：{status}。")
        lineage = raw_control.get("lineage", {})
        if not isinstance(lineage, dict):
            raise FactorModelReleaseError(f"分类控制 {code} 的血缘必须是对象。")
        normalized: dict[str, object] = {
            "status": status,
            "lineage": {
                str(lineage_key): lineage_value for lineage_key, lineage_value in lineage.items()
            },
        }
        if raw_control.get("reason") is not None:
            normalized["reason"] = str(raw_control["reason"]).strip()
        if status in {"ready", "external_review"}:
            label = str(raw_control.get("label", "")).strip()
            name = str(raw_control.get("name", label)).strip()
            scheme = str(raw_control.get("scheme", "")).strip().upper()
            evidence_id = str(raw_control.get("evidence_id", "")).strip()
            evidence_hash = str(raw_control.get("evidence_hash", "")).strip()
            if not label or not name or not scheme or not evidence_id or not evidence_hash:
                raise FactorModelReleaseError(
                    f"分类控制 {code} 必须声明标签、名称、体系和证据标识。"
                )
            normalized.update(
                {
                    "label": label,
                    "name": name,
                    "scheme": scheme,
                    "evidence_id": evidence_id,
                    "evidence_hash": evidence_hash,
                }
            )
        controls[code] = normalized
    return controls


def _validate_factor_history(
    history: dict[date, list[NormalizedFactorRecord]],
) -> list[dict[str, object]]:
    selected_definitions: list[dict[str, object]] | None = None
    for exposure_date, records in sorted(history.items()):
        try:
            _validate_cross_section(records)
        except FactorModelReleaseError as exc:
            raise FactorModelReleaseError(
                f"{exposure_date.isoformat()} 横截面无效：{exc}"
            ) from None
        definitions = _factor_definitions(records)
        if selected_definitions is None:
            selected_definitions = definitions
        elif definitions != selected_definitions:
            raise FactorModelReleaseError("历史横截面的因子名称、公式或目录不一致。")
    if selected_definitions is None:
        raise FactorModelReleaseError("因子制品没有有效历史横截面。")
    return selected_definitions


def _build_factor_risk_model(
    history: dict[date, list[NormalizedFactorRecord]],
) -> tuple[FactorRiskModelResult | None, list[dict[str, object]]]:
    raw_cross_sections: list[PreparedFactorCrossSection] = []
    declared_control_codes: set[str] = {"industry"}
    for exposure_date, records in sorted(history.items()):
        by_instrument: dict[str, list[NormalizedFactorRecord]] = {}
        for item in records:
            by_instrument.setdefault(item.instrument_id, []).append(item)
        exposures: dict[str, dict[str, float]] = {}
        forward_returns: dict[str, float] = {}
        regression_weights: dict[str, float] = {}
        weight_schemes: set[str] = set()
        control_groups: dict[str, dict[str, str]] = {}
        control_schemes: dict[str, set[str]] = {}
        return_dates: set[date] = set()
        for instrument_id, instrument_records in by_instrument.items():
            if any(
                item.forward_return_status != "ready"
                or item.forward_return is None
                or item.forward_return_date is None
                for item in instrument_records
            ):
                continue
            instrument_return_dates = {item.forward_return_date for item in instrument_records}
            instrument_returns = {item.forward_return for item in instrument_records}
            if len(instrument_return_dates) != 1 or len(instrument_returns) != 1:
                continue
            return_date = next(iter(instrument_return_dates))
            forward_return = next(iter(instrument_returns))
            assert return_date is not None
            assert forward_return is not None
            return_dates.add(return_date)
            exposures[instrument_id] = {
                item.factor_code: float(item.exposure) for item in instrument_records
            }
            forward_returns[instrument_id] = float(forward_return)
            first_record = instrument_records[0]
            if (
                first_record.regression_weight_status == "ready"
                and first_record.regression_weight is not None
                and first_record.regression_weight_scheme is not None
            ):
                regression_weights[instrument_id] = float(first_record.regression_weight)
                weight_schemes.add(first_record.regression_weight_scheme)
            if (
                first_record.industry_classification_status in {"ready", "external_review"}
                and first_record.industry_code is not None
                and first_record.industry_classification_scheme is not None
            ):
                control_groups.setdefault("industry", {})[instrument_id] = (
                    first_record.industry_code
                )
                control_schemes.setdefault("industry", set()).add(
                    first_record.industry_classification_scheme
                )
            declared_control_codes.update(first_record.categorical_controls)
            for control_code, control in first_record.categorical_controls.items():
                if control.get("status") not in {"ready", "external_review"}:
                    continue
                label = str(control.get("label", "")).strip()
                scheme = str(control.get("scheme", "")).strip()
                if not label or not scheme:
                    continue
                existing_label = control_groups.setdefault(
                    control_code,
                    {},
                ).get(instrument_id)
                if existing_label is not None and existing_label != label:
                    raise FactorModelReleaseError(f"分类控制 {control_code} 与兼容行业字段不一致。")
                control_groups[control_code][instrument_id] = label
                control_schemes.setdefault(control_code, set()).add(scheme)
        if exposures and len(return_dates) == 1:
            raw_cross_sections.append(
                PreparedFactorCrossSection(
                    exposure_date=exposure_date,
                    return_date=next(iter(return_dates)),
                    exposures=exposures,
                    forward_returns=forward_returns,
                    regression_weights=regression_weights,
                    weight_schemes=weight_schemes,
                    control_groups=control_groups,
                    control_schemes=control_schemes,
                )
            )
    weighted_ready = bool(raw_cross_sections) and all(
        len(item.regression_weights) == len(item.exposures) and len(item.weight_schemes) == 1
        for item in raw_cross_sections
    )
    all_weight_schemes = {scheme for item in raw_cross_sections for scheme in item.weight_schemes}
    weighted_ready = weighted_ready and len(all_weight_schemes) == 1
    control_statuses: dict[str, str] = {}
    normalized_control_schemes: dict[str, str] = {}
    for control_code in sorted(declared_control_codes):
        schemes = {
            scheme
            for item in raw_cross_sections
            for scheme in item.control_schemes.get(control_code, set())
        }
        if len(schemes) == 1:
            normalized_control_schemes[control_code] = next(iter(schemes))
        fully_covered = bool(raw_cross_sections) and all(
            len(item.control_groups.get(control_code, {})) == len(item.exposures)
            and len(item.control_schemes.get(control_code, set())) == 1
            for item in raw_cross_sections
        )
        category_counts_ready = fully_covered and all(
            min(
                list(item.control_groups[control_code].values()).count(category)
                for category in set(item.control_groups[control_code].values())
            )
            >= 2
            for item in raw_cross_sections
        )
        has_multiple_categories = fully_covered and all(
            len(set(item.control_groups[control_code].values())) >= 2 for item in raw_cross_sections
        )
        if fully_covered and not has_multiple_categories and len(schemes) == 1:
            control_statuses[control_code] = "not_applicable"
        elif (
            fully_covered
            and has_multiple_categories
            and category_counts_ready
            and len(schemes) == 1
        ):
            control_statuses[control_code] = "ready"
        else:
            control_statuses[control_code] = "not_available"
    findings: list[dict[str, object]] = []
    if not weighted_ready:
        findings.append(
            {
                "code": "factor_regression_equal_weight_fallback",
                "severity": "warning",
                "message": ("历史截面没有完整且一致的正式权重，因子收益使用等权回归。"),
            }
        )
    if control_statuses.get("industry") != "ready":
        findings.append(
            {
                "code": "factor_industry_control_unavailable",
                "severity": "warning",
                "message": ("历史截面没有完整且一致的行业分类，因子收益未执行行业控制。"),
            }
        )
    control_labels = {
        "country": "国家/地区",
        "fundamental_profitability": "盈利能力",
        "fundamental_leverage": "杠杆",
    }
    for control_code in sorted(set(control_statuses) - {"industry"}):
        status = control_statuses[control_code]
        if status == "not_available":
            findings.append(
                {
                    "code": f"factor_{control_code}_control_unavailable",
                    "severity": "warning",
                    "message": (
                        f"历史截面没有完整且一致的"
                        f"{control_labels.get(control_code, control_code)}分类证据，"
                        "该控制组未进入因子收益回归。"
                    ),
                }
            )
    cross_sections = [
        FactorCrossSection(
            exposure_date=item.exposure_date,
            return_date=item.return_date,
            exposures=item.exposures,
            forward_returns=item.forward_returns,
            weights=(item.regression_weights if weighted_ready else None),
            categorical_controls={
                control_code: item.control_groups[control_code]
                for control_code, status in control_statuses.items()
                if status == "ready"
            },
        )
        for item in raw_cross_sections
    ]
    try:
        result = estimate_factor_risk_model(
            cross_sections=cross_sections,
            regression_weight_scheme=(
                next(iter(all_weight_schemes)) if weighted_ready else "equal"
            ),
            industry_classification_scheme=(
                normalized_control_schemes.get("industry")
                if control_statuses.get("industry") == "ready"
                else None
            ),
            categorical_control_schemes={
                control_code: normalized_control_schemes[control_code]
                for control_code, status in control_statuses.items()
                if status == "ready" and control_code in normalized_control_schemes
            },
        )
        return (
            replace(
                result,
                categorical_control_statuses=control_statuses,
                categorical_control_schemes=normalized_control_schemes,
                industry_control_status=(
                    "ready" if control_statuses.get("industry") == "ready" else "insufficient"
                ),
                industry_classification_scheme=(
                    normalized_control_schemes.get("industry")
                    if control_statuses.get("industry") == "ready"
                    else None
                ),
            ),
            findings,
        )
    except FactorRiskModelError as exc:
        return None, [
            *findings,
            {
                "code": "factor_risk_history_insufficient",
                "severity": "warning",
                "message": str(exc),
                "eligible_cross_section_count": len(cross_sections),
            },
        ]


def _serialize_factor_returns(
    result: FactorRiskModelResult,
) -> list[dict[str, object]]:
    return [
        {
            "exposure_date": observation.exposure_date.isoformat(),
            "return_date": observation.return_date.isoformat(),
            "factor_returns": observation.factor_returns,
            "intercept": observation.intercept,
            "cross_section_size": observation.cross_section_size,
            "r_squared": observation.r_squared,
            "residual_volatility": observation.residual_volatility,
            "industry_returns": observation.industry_returns,
            "reference_industry": observation.reference_industry,
            "control_returns": observation.control_returns,
            "reference_controls": observation.reference_controls,
            "effective_sample_size": observation.effective_sample_size,
        }
        for observation in result.returns
    ]


def _validate_cross_section(records: list[NormalizedFactorRecord]) -> None:
    if not records:
        raise FactorModelReleaseError("所选日期没有可发布的因子载荷。")
    instrument_sets: dict[str, set[str]] = {}
    definitions: dict[str, tuple[str, str]] = {}
    values_by_factor: dict[str, list[float]] = {}
    metadata_by_instrument: dict[str, tuple[object, ...]] = {}
    for item in records:
        instrument_sets.setdefault(item.factor_code, set()).add(item.instrument_id)
        values_by_factor.setdefault(item.factor_code, []).append(float(item.exposure))
        definition = (item.factor_name, item.factor_formula)
        existing_definition = definitions.setdefault(item.factor_code, definition)
        if existing_definition != definition:
            raise FactorModelReleaseError(f"因子 {item.factor_code} 的名称或公式在制品内不一致。")
        metadata = (
            item.forward_return,
            item.forward_return_date,
            item.forward_return_status,
            item.regression_weight,
            item.regression_weight_scheme,
            item.regression_weight_status,
            item.industry_code,
            item.industry_classification_scheme,
            item.industry_classification_level,
            item.industry_classification_record_id,
            item.industry_classification_source_hash,
            item.industry_classification_status,
            _canonical_hash(item.categorical_controls),
        )
        existing_metadata = metadata_by_instrument.setdefault(
            item.instrument_id,
            metadata,
        )
        if existing_metadata != metadata:
            raise FactorModelReleaseError(
                f"证券 {item.instrument_id} 的收益、权重或分类控制元数据在因子间不一致。"
            )
    reference_set = next(iter(instrument_sets.values()))
    for factor_code, instrument_ids in sorted(instrument_sets.items()):
        if len(instrument_ids) < MINIMUM_CROSS_SECTION_SIZE:
            raise FactorModelReleaseError(
                f"因子 {factor_code} 至少需要 {MINIMUM_CROSS_SECTION_SIZE} 个证券形成横截面。"
            )
        if instrument_ids != reference_set:
            raise FactorModelReleaseError("所有因子必须覆盖同一组永久证券身份。")
        values = values_by_factor[factor_code]
        mean = statistics.fmean(values)
        standard_deviation = statistics.pstdev(values)
        if not math.isfinite(mean) or abs(mean) > 0.25:
            raise FactorModelReleaseError(
                f"因子 {factor_code} 的横截面均值 {mean:.4f} 不符合 zscore 口径。"
            )
        if not 0.5 <= standard_deviation <= 1.5:
            raise FactorModelReleaseError(
                f"因子 {factor_code} 的横截面标准差 {standard_deviation:.4f} 不符合 zscore 口径。"
            )


def _factor_definitions(
    records: list[NormalizedFactorRecord],
) -> list[dict[str, object]]:
    definitions: dict[str, NormalizedFactorRecord] = {}
    for item in records:
        definitions.setdefault(item.factor_code, item)
    return [
        {
            "code": code,
            "name": item.factor_name,
            "formula": item.factor_formula,
            "normalization": "zscore",
            "unit": "sigma",
        }
        for code, item in sorted(definitions.items())
    ]


def _ensure_provider(db: Session) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == PROVIDER_CODE))
    if provider is not None:
        return provider
    provider = DataProviderRecord(
        code=PROVIDER_CODE,
        name="WealthQuant 已批准研究因子制品",
        provider_type="research_artifact",
        config={
            "contract": ARTIFACT_CONTRACT,
            "normalization": "zscore",
            "minimum_cross_section_size": MINIMUM_CROSS_SECTION_SIZE,
        },
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def _canonical_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
