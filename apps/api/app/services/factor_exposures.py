from __future__ import annotations

import hashlib
import json
import math
import statistics
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ, ensure_china_timezone, now_china
from app.models import (
    AdjustmentFactorRecord,
    DailyBarRecord,
    DataProviderRecord,
    FactorDefinition,
    FactorExposureRecord,
    FactorModelRelease,
    Instrument,
)
from app.risk.budget import FACTOR_MODEL_CODES
from app.services.factor_model_releases import get_factor_model_release_by_code
from app.services.price_adjustments import adjust_price

LEGACY_MODEL_CODE = "WEALTHQUANT_PRICE_STYLE_V1"
MODEL_CODE = "WEALTHQUANT_STYLE_RISK_V2"
PROVIDER_CODE = "wealthquant_factor_model"
SUPPORTED_FACTORS = {
    "realized_volatility_60d": {
        "name": "60 日年化实现波动率",
        "formula": "stdev(simple_return(adjusted_close), 60) * sqrt(252)",
        "minimum_observations": 61,
    },
    "momentum_12_1": {
        "name": "12-1 动量",
        "formula": "adjusted_close[t-21] / adjusted_close[t-252] - 1",
        "minimum_observations": 253,
    },
    "market_beta_252d": {
        "name": "252 日市场 Beta",
        "formula": (
            "cov(asset_simple_return, benchmark_simple_return) / var(benchmark_simple_return)"
        ),
        "minimum_observations": 253,
    },
}
FACTOR_MINIMUM_OBSERVATIONS = {
    "realized_volatility_60d": 61,
    "momentum_12_1": 253,
    "market_beta_252d": 253,
}
MARKET_BETA_CANDIDATE_OBSERVATIONS = 380


class FactorExposureError(ValueError):
    """因子暴露无法使用正式点时数据可靠计算。"""


@dataclass(frozen=True)
class AdjustedPriceHistory:
    bars: list[DailyBarRecord]
    factors_by_date: dict[date, AdjustmentFactorRecord]
    prices_by_date: dict[date, float]


def ensure_factor_exposures(
    db: Session,
    *,
    instrument: Instrument,
    as_of: date,
    factor_codes: Iterable[str],
    model_code: str = MODEL_CODE,
    benchmark_instrument: Instrument | None = None,
    owner_user_id: str | None = None,
) -> dict[str, FactorExposureRecord]:
    normalized_model = model_code.strip().upper()
    built_in_codes = FACTOR_MODEL_CODES.get(normalized_model)
    supported_codes: set[str] | None = set(built_in_codes) if built_in_codes is not None else None
    factor_model_release: FactorModelRelease | None = None
    if supported_codes is None:
        if owner_user_id is not None:
            factor_model_release = get_factor_model_release_by_code(
                db,
                owner_user_id=owner_user_id,
                model_code=normalized_model,
            )
        if factor_model_release is None:
            raise FactorExposureError(
                f"暂不支持因子模型 {normalized_model}；"
                "请选择内置模型或当前用户已发布的研究因子模型。"
            )
        supported_codes = {
            str(item["code"])
            for item in factor_model_release.factor_definitions
            if isinstance(item, dict) and item.get("code")
        }
    normalized_codes = sorted({code.strip().lower() for code in factor_codes if code.strip()})
    unsupported = [code for code in normalized_codes if code not in supported_codes]
    if unsupported:
        raise FactorExposureError(f"因子模型不支持：{','.join(unsupported)}。")
    if not normalized_codes:
        return {}

    knowledge_cutoff = datetime.combine(as_of, time.max, tzinfo=CHINA_TZ)
    if factor_model_release is not None:
        return _load_research_factor_exposures(
            db,
            instrument=instrument,
            as_of=as_of,
            knowledge_cutoff=knowledge_cutoff,
            factor_codes=normalized_codes,
            release=factor_model_release,
        )
    maximum_observations = (
        MARKET_BETA_CANDIDATE_OBSERVATIONS
        if "market_beta_252d" in normalized_codes
        else max(FACTOR_MINIMUM_OBSERVATIONS[code] for code in normalized_codes)
    )
    candidate_bars = _load_daily_bars(
        db,
        instrument=instrument,
        as_of=as_of,
        knowledge_cutoff=knowledge_cutoff,
        limit=maximum_observations,
    )
    required_asset_dates: set[date] = set()
    standalone_codes = [code for code in normalized_codes if code != "market_beta_252d"]
    if standalone_codes:
        standalone_observations = max(
            FACTOR_MINIMUM_OBSERVATIONS[code] for code in standalone_codes
        )
        required_asset_dates.update(
            bar.trade_date for bar in candidate_bars[-standalone_observations:]
        )
    benchmark_history: AdjustedPriceHistory | None = None
    benchmark_candidate_bars: list[DailyBarRecord] = []
    if "market_beta_252d" in normalized_codes:
        if benchmark_instrument is None:
            raise FactorExposureError(
                "市场 Beta 需要投资政策绑定正式绩效基准；请先填写基准市场和证券代码。"
            )
        benchmark_candidate_bars = _load_daily_bars(
            db,
            instrument=benchmark_instrument,
            as_of=as_of,
            knowledge_cutoff=knowledge_cutoff,
            limit=MARKET_BETA_CANDIDATE_OBSERVATIONS,
        )
        common_dates = sorted(
            {bar.trade_date for bar in candidate_bars}
            & {bar.trade_date for bar in benchmark_candidate_bars}
        )
        required = FACTOR_MINIMUM_OBSERVATIONS["market_beta_252d"]
        if len(common_dates) < required:
            raise FactorExposureError(
                f"{instrument.market.code}:{instrument.symbol} 与基准 "
                f"{benchmark_instrument.market.code}:{benchmark_instrument.symbol} "
                f"至少需要 {required} 个共同交易日，当前只有 {len(common_dates)} 个。"
            )
        beta_dates = set(common_dates[-required:])
        required_asset_dates.update(beta_dates)
        benchmark_history = _load_adjusted_price_history(
            db,
            instrument=benchmark_instrument,
            bars=[bar for bar in benchmark_candidate_bars if bar.trade_date in beta_dates],
            knowledge_cutoff=knowledge_cutoff,
        )
    history = _load_adjusted_price_history(
        db,
        instrument=instrument,
        bars=[bar for bar in candidate_bars if bar.trade_date in required_asset_dates],
        knowledge_cutoff=knowledge_cutoff,
    )

    provider = _ensure_derived_provider(db)
    definitions = _ensure_factor_definitions(db, normalized_codes)
    records: dict[str, FactorExposureRecord] = {}
    for code in normalized_codes:
        required = FACTOR_MINIMUM_OBSERVATIONS[code]
        if len(history.bars) < required:
            raise FactorExposureError(
                f"{instrument.market.code}:{instrument.symbol} 的 {code} "
                f"至少需要 {required} 个交易日，当前只有 {len(history.bars)} 个。"
            )
        benchmark_source: dict[str, object] | None = None
        benchmark_bars: list[DailyBarRecord] = []
        benchmark_factors: list[AdjustmentFactorRecord] = []
        if code == "market_beta_252d":
            assert benchmark_instrument is not None
            assert benchmark_history is not None
            common_dates = sorted(
                set(history.prices_by_date) & set(benchmark_history.prices_by_date)
            )
            if len(common_dates) < required:
                raise FactorExposureError(
                    f"{instrument.market.code}:{instrument.symbol} 与基准 "
                    f"{benchmark_instrument.market.code}:{benchmark_instrument.symbol} "
                    f"至少需要 {required} 个共同交易日，当前只有 {len(common_dates)} 个。"
                )
            used_dates = common_dates[-required:]
            exposure = _calculate_market_beta(
                [history.prices_by_date[value] for value in used_dates],
                [benchmark_history.prices_by_date[value] for value in used_dates],
            )
            bars_by_date = {bar.trade_date: bar for bar in history.bars}
            benchmark_bars_by_date = {bar.trade_date: bar for bar in benchmark_history.bars}
            used_bars = [bars_by_date[value] for value in used_dates]
            used_factors = [history.factors_by_date[value] for value in used_dates]
            benchmark_bars = [benchmark_bars_by_date[value] for value in used_dates]
            benchmark_factors = [benchmark_history.factors_by_date[value] for value in used_dates]
            benchmark_source = {
                "instrument_id": benchmark_instrument.id,
                "market": benchmark_instrument.market.code,
                "symbol": benchmark_instrument.symbol,
                **_input_versions(
                    bars=benchmark_bars,
                    factors=benchmark_factors,
                ),
            }
        else:
            prices = [history.prices_by_date[bar.trade_date] for bar in history.bars]
            exposure = _calculate_exposure(code, prices)
            used_bars = history.bars[-required:]
            used_factors = [history.factors_by_date[bar.trade_date] for bar in used_bars]
        source_payload = {
            "model_code": normalized_model,
            "factor_code": code,
            "formula": SUPPORTED_FACTORS[code]["formula"],
            **_input_versions(bars=used_bars, factors=used_factors),
            "benchmark": benchmark_source,
        }
        source_hash = _canonical_hash(source_payload)
        exposure_as_of = used_bars[-1].trade_date
        existing = db.scalar(
            select(FactorExposureRecord).where(
                FactorExposureRecord.instrument_id == instrument.id,
                FactorExposureRecord.factor_code == code,
                FactorExposureRecord.model_code == normalized_model,
                FactorExposureRecord.as_of == exposure_as_of,
                FactorExposureRecord.source_hash == source_hash,
            )
        )
        if existing is not None:
            records[code] = existing
            continue
        known_at = max(
            [ensure_china_timezone(bar.created_at) for bar in used_bars]
            + [
                ensure_china_timezone(factor.known_at)
                for factor in [*used_factors, *benchmark_factors]
            ]
            + [ensure_china_timezone(bar.created_at) for bar in benchmark_bars]
        )
        record = FactorExposureRecord(
            provider=provider,
            instrument=instrument,
            factor_code=code,
            model_code=normalized_model,
            as_of=exposure_as_of,
            exposure=exposure,
            observation_count=required,
            source_hash=source_hash,
            known_at=known_at,
            ingested_at=now_china(),
            data_lineage={
                **source_payload,
                "factor_definition_id": definitions[code].id,
                "requested_as_of": as_of.isoformat(),
                "price_field": "adjusted_close",
            },
        )
        db.add(record)
        db.flush()
        records[code] = record
    return records


def _load_research_factor_exposures(
    db: Session,
    *,
    instrument: Instrument,
    as_of: date,
    knowledge_cutoff: datetime,
    factor_codes: list[str],
    release: FactorModelRelease,
) -> dict[str, FactorExposureRecord]:
    records: dict[str, FactorExposureRecord] = {}
    for factor_code in factor_codes:
        record = db.scalar(
            select(FactorExposureRecord)
            .where(
                FactorExposureRecord.factor_model_release_id == release.id,
                FactorExposureRecord.instrument_id == instrument.id,
                FactorExposureRecord.factor_code == factor_code,
                FactorExposureRecord.model_code == release.model_code,
                FactorExposureRecord.as_of <= as_of,
                FactorExposureRecord.known_at <= knowledge_cutoff,
            )
            .order_by(
                FactorExposureRecord.as_of.desc(),
                FactorExposureRecord.known_at.desc(),
                FactorExposureRecord.ingested_at.desc(),
            )
        )
        if record is None:
            raise FactorExposureError(
                f"{instrument.market.code}:{instrument.symbol} 在模型 "
                f"{release.model_code} 中缺少截至 {as_of.isoformat()} 可知的 "
                f"{factor_code} 载荷。"
            )
        lineage = record.data_lineage
        if (
            lineage.get("contract") != "wealthquant.factor-exposures.v1"
            or lineage.get("factor_model_release_id") != release.id
            or lineage.get("factor_model_release_hash") != release.source_hash
        ):
            raise FactorExposureError(
                f"{instrument.market.code}:{instrument.symbol} 的 {factor_code} "
                "研究制品血缘与正式发布版本不一致。"
            )
        records[factor_code] = record
    return records


def _load_adjusted_price_history(
    db: Session,
    *,
    instrument: Instrument,
    bars: list[DailyBarRecord],
    knowledge_cutoff: datetime,
) -> AdjustedPriceHistory:
    if not bars:
        raise FactorExposureError(
            f"{instrument.market.code}:{instrument.symbol} 缺少因子计算所需正式日线。"
        )
    bar_dates = [bar.trade_date for bar in bars]
    factor_versions = list(
        db.scalars(
            select(AdjustmentFactorRecord)
            .where(
                AdjustmentFactorRecord.instrument_id == instrument.id,
                AdjustmentFactorRecord.trade_date.in_(bar_dates),
                AdjustmentFactorRecord.known_at <= knowledge_cutoff,
            )
            .order_by(
                AdjustmentFactorRecord.trade_date.asc(),
                AdjustmentFactorRecord.known_at.desc(),
                AdjustmentFactorRecord.ingested_at.desc(),
            )
        )
    )
    factors_by_date: dict[date, AdjustmentFactorRecord] = {}
    for factor in factor_versions:
        factors_by_date.setdefault(factor.trade_date, factor)
    missing_adjustments = [value.isoformat() for value in bar_dates if value not in factors_by_date]
    if missing_adjustments:
        sample = ",".join(missing_adjustments[:3])
        suffix = " 等" if len(missing_adjustments) > 3 else ""
        raise FactorExposureError(
            f"{instrument.market.code}:{instrument.symbol} 缺少 {sample}{suffix} 的点时复权因子。"
        )
    prices_by_date: dict[date, float] = {}
    for bar in bars:
        factor = factors_by_date[bar.trade_date]
        adjusted_close = adjust_price(
            Decimal(bar.close),
            factor=Decimal(factor.adj_factor),
            mode="hfq",
        )
        if adjusted_close <= 0:
            raise FactorExposureError(
                f"{instrument.market.code}:{instrument.symbol} 在 {bar.trade_date} "
                "存在非正复权收盘价。"
            )
        prices_by_date[bar.trade_date] = float(adjusted_close)
    return AdjustedPriceHistory(
        bars=bars,
        factors_by_date=factors_by_date,
        prices_by_date=prices_by_date,
    )


def _load_daily_bars(
    db: Session,
    *,
    instrument: Instrument,
    as_of: date,
    knowledge_cutoff: datetime,
    limit: int,
) -> list[DailyBarRecord]:
    bars = list(
        db.scalars(
            select(DailyBarRecord)
            .where(
                DailyBarRecord.instrument_id == instrument.id,
                DailyBarRecord.trade_date <= as_of,
                DailyBarRecord.created_at <= knowledge_cutoff,
            )
            .order_by(DailyBarRecord.trade_date.desc())
            .limit(limit)
        )
    )
    bars.reverse()
    if not bars:
        raise FactorExposureError(
            f"{instrument.market.code}:{instrument.symbol} 截至 {as_of} 缺少正式日线。"
        )
    return bars


def _calculate_exposure(code: str, adjusted_closes: list[float]) -> Decimal:
    if code == "realized_volatility_60d":
        prices = adjusted_closes[-61:]
        returns = [prices[index] / prices[index - 1] - 1 for index in range(1, len(prices))]
        return Decimal(str(statistics.stdev(returns) * math.sqrt(252))).quantize(
            Decimal("0.00000001")
        )
    if code == "momentum_12_1":
        prices = adjusted_closes[-253:]
        return Decimal(str(prices[-22] / prices[0] - 1)).quantize(Decimal("0.00000001"))
    raise FactorExposureError(f"因子模型不支持：{code}。")


def _calculate_market_beta(
    asset_prices: list[float],
    benchmark_prices: list[float],
) -> Decimal:
    asset_returns = [
        asset_prices[index] / asset_prices[index - 1] - 1 for index in range(1, len(asset_prices))
    ]
    benchmark_returns = [
        benchmark_prices[index] / benchmark_prices[index - 1] - 1
        for index in range(1, len(benchmark_prices))
    ]
    benchmark_variance = statistics.variance(benchmark_returns)
    if benchmark_variance <= 1e-16:
        raise FactorExposureError("绩效基准收益方差为零，无法计算市场 Beta。")
    beta = statistics.covariance(asset_returns, benchmark_returns) / benchmark_variance
    return Decimal(str(beta)).quantize(Decimal("0.00000001"))


def _input_versions(
    *,
    bars: list[DailyBarRecord],
    factors: list[AdjustmentFactorRecord],
) -> dict[str, object]:
    return {
        "daily_bar_ids": [bar.id for bar in bars],
        "daily_bar_versions": [
            {
                "id": bar.id,
                "trade_date": bar.trade_date.isoformat(),
                "close": str(bar.close),
                "created_at": ensure_china_timezone(bar.created_at).isoformat(),
            }
            for bar in bars
        ],
        "adjustment_factor_versions": [
            {"id": factor.id, "source_hash": factor.source_hash} for factor in factors
        ],
    }


def _ensure_derived_provider(db: Session) -> DataProviderRecord:
    provider = db.scalar(select(DataProviderRecord).where(DataProviderRecord.code == PROVIDER_CODE))
    if provider is not None:
        return provider
    provider = DataProviderRecord(
        code=PROVIDER_CODE,
        name="WealthQuant 价格风格因子模型",
        provider_type="derived",
        config={
            "model_codes": [LEGACY_MODEL_CODE, MODEL_CODE],
            "input_requirements": ["daily_bars", "adjustment_factors"],
        },
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def _ensure_factor_definitions(
    db: Session,
    factor_codes: list[str],
) -> dict[str, FactorDefinition]:
    existing = {
        definition.code: definition
        for definition in db.scalars(
            select(FactorDefinition).where(FactorDefinition.code.in_(factor_codes))
        )
    }
    for code in factor_codes:
        if code in existing:
            continue
        metadata = SUPPORTED_FACTORS[code]
        definition = FactorDefinition(
            code=code,
            name=str(metadata["name"]),
            description="WealthQuant 可解释风格与基准相对风险因子。",
            formula=str(metadata["formula"]),
        )
        db.add(definition)
        db.flush()
        existing[code] = definition
    return existing


def _canonical_hash(payload: dict[str, object]) -> str:
    serialized = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
