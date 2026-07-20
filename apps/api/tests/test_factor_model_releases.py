import statistics
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.artifacts.storage import LocalObjectStorage
from app.core.config import Settings
from app.core.time import now_china
from app.db.base import Base
from app.models import (
    Exchange,
    FactorExposureRecord,
    Instrument,
    JobRun,
    Market,
    Portfolio,
    ResearchRun,
    RunArtifact,
    TargetPortfolio,
    TargetPosition,
    TargetPositionFactorExposure,
    User,
)
from app.services.factor_exposures import ensure_factor_exposures
from app.services.factor_model_releases import (
    FactorModelReleaseError,
    publish_factor_model_release,
)
from app.services.risk_analytics import _build_target_factor_analysis
from app.services.risk_budget import create_risk_budget
from app.services.run_artifacts import build_result_artifact_payloads, encode_artifact


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


def seed_approved_factor_run(
    db: Session,
    *,
    storage: LocalObjectStorage,
    values: list[float] | None = None,
    instrument_count: int = 3,
    exposure_date_count: int = 1,
    include_forward_returns: bool = False,
) -> tuple[User, ResearchRun, list[Instrument]]:
    user = User(
        email="factor-release@example.com",
        display_name="因子发布测试",
        password_hash="test",
        is_active=True,
    )
    market = Market(
        code="CN",
        name="A 股",
        country_code="CN",
        currency="CNY",
        timezone="Asia/Shanghai",
    )
    exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
    instruments = [
        Instrument(
            market=market,
            exchange=exchange,
            symbol=f"60000{index}.SS",
            name=f"横截面证券 {index}",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        for index in range(instrument_count)
    ]
    db.add_all([user, market, exchange, *instruments])
    db.flush()
    timestamp = now_china()
    job = JobRun(
        owner_user_id=user.id,
        job_type="python_backtest",
        queue="research",
        status="succeeded",
        progress=100,
        input_hash="1" * 64,
        payload={},
        result={},
        started_at=timestamp,
        finished_at=timestamp,
    )
    db.add(job)
    db.flush()
    run = ResearchRun(
        job_run_id=job.id,
        owner_user_id=user.id,
        run_type="python_backtest",
        name="横截面质量因子",
        status="completed",
        review_status="approved",
        review_version=1,
        review_note="确认点时数据和横截面标准化。",
        reviewed_at=timestamp,
        reviewed_by_user_id=user.id,
        quality_status="ready",
        quality_findings=[],
        quality_policy_version="personal-medium-low-frequency-v1",
        quality_policy_snapshot={},
        engine="wealthquant_python_v1",
        market="CN",
        universe={
            "symbols": [item.symbol for item in instruments],
            "instrument_ids_by_symbol": {item.symbol: item.id for item in instruments},
        },
        start_date=date(2025, 1, 1),
        end_date=date(2026, 7, 18),
        parameters={},
        data_items=["cn_a_daily_bars"],
        metrics={"sharpe_ratio": 1.2},
        summary="测试研究运行。",
        input_hash="1" * 64,
        code_hash="2" * 64,
        dataset_snapshot_hash="3" * 64,
        environment_hash="4" * 64,
        result_hash="5" * 64,
        started_at=timestamp,
        finished_at=timestamp,
    )
    db.add(run)
    db.flush()
    raw_exposures = [float(index) - (instrument_count - 1) / 2 for index in range(instrument_count)]
    exposure_std = statistics.pstdev(raw_exposures)
    exposures = values or [value / exposure_std for value in raw_exposures]
    last_exposure_date = date(2026, 7, 18)
    first_exposure_date = last_exposure_date - timedelta(days=exposure_date_count - 1)
    records = []
    for day_index in range(exposure_date_count):
        exposure_date = first_exposure_date + timedelta(days=day_index)
        return_date = exposure_date + timedelta(days=1)
        factor_return = 0.0005 + day_index * 0.00001
        for instrument_index, (instrument, exposure) in enumerate(
            zip(instruments, exposures, strict=True)
        ):
            values_payload: dict[str, object] = {
                "record_type": "factor_exposure",
                "contract": "wealthquant.factor-exposure-record.v1",
                "instrument_id": instrument.id,
                "market": "CN",
                "symbol": instrument.symbol,
                "factor_code": "quality_zscore",
                "factor_name": "质量 Z 分数",
                "factor_formula": "zscore(roe - debt_to_assets)",
                "exposure": exposure,
                "observation_count": 252,
                "normalization": "zscore",
            }
            if include_forward_returns:
                values_payload.update(
                    {
                        "forward_return": 0.0002 + exposure * factor_return,
                        "forward_return_date": return_date.isoformat(),
                        "forward_return_horizon": "next-session-close-to-close",
                        "forward_return_status": "ready",
                        "forward_return_lineage": {
                            "price_semantics": "point-in-time-adjusted-close"
                        },
                        "regression_weight": instrument_index + 1,
                        "regression_weight_scheme": ("sqrt-trailing-20-session-amount-v1"),
                        "regression_weight_status": "ready",
                        "regression_weight_lineage": {"source": "frozen-research-daily-bars"},
                        "industry_code": f"industry-{instrument_index % 3}",
                        "industry_name": f"行业 {instrument_index % 3}",
                        "industry_classification_scheme": ("TUSHARE_INDUSTRY"),
                        "industry_classification_level": 1,
                        "industry_classification_record_id": (f"classification-{instrument_index}"),
                        "industry_classification_source_hash": "c" * 64,
                        "industry_classification_status": "ready",
                        "categorical_controls": {
                            "country": {
                                "label": "CN",
                                "name": "CN",
                                "scheme": ("ISO_3166_1_ALPHA2_MARKET_MASTER_V1"),
                                "status": "ready",
                                "evidence_id": market.id,
                                "evidence_hash": "a" * 64,
                                "lineage": {"source": "market-master"},
                            },
                            "fundamental_profitability": {
                                "label": ("low", "medium", "high")[instrument_index % 3],
                                "name": ("low", "medium", "high")[instrument_index % 3],
                                "scheme": "POINT_IN_TIME_ROE_BUCKETS_V1",
                                "status": "ready",
                                "evidence_id": (f"fundamental-{instrument_index}"),
                                "evidence_hash": "b" * 64,
                                "lineage": {"source": "data-item-record"},
                            },
                            "fundamental_leverage": {
                                "label": ("low" if instrument_index % 2 == 0 else "high"),
                                "name": ("low" if instrument_index % 2 == 0 else "high"),
                                "scheme": ("POINT_IN_TIME_DEBT_TO_ASSETS_BUCKETS_V1"),
                                "status": "ready",
                                "evidence_id": (f"fundamental-{instrument_index}"),
                                "evidence_hash": "b" * 64,
                                "lineage": {"source": "data-item-record"},
                            },
                        },
                    }
                )
            records.append(
                {
                    "trade_date": exposure_date.isoformat(),
                    "values": values_payload,
                }
            )
    payload = {
        "schema_version": 1,
        "contract": "wealthquant.factor-exposures.v1",
        "normalization": "zscore",
        "records": records,
    }
    encoded = encode_artifact(payload)
    stored = storage.put_bytes(
        object_key=f"research/{user.id}/{job.id}/factor_exposures.json.gz",
        content=encoded,
        media_type="application/json",
        content_encoding="gzip",
    )
    artifact = RunArtifact(
        research_run=run,
        kind="factor_exposures",
        storage_backend=stored.backend,
        bucket=stored.bucket,
        object_key=stored.object_key,
        media_type="application/json",
        content_encoding="gzip",
        size_bytes=stored.size_bytes,
        sha256=stored.sha256,
        row_count=len(records),
        artifact_metadata={
            "contract": "wealthquant.factor-exposures.v1",
            "normalization": "zscore",
        },
    )
    db.add(artifact)
    db.flush()
    return user, run, instruments


def test_approved_factor_artifact_publishes_idempotent_release(
    tmp_path: Path,
) -> None:
    db = build_session()
    storage = LocalObjectStorage(str(tmp_path))
    user, run, instruments = seed_approved_factor_run(db, storage=storage)
    settings = Settings(artifact_local_root=str(tmp_path))

    first = publish_factor_model_release(
        db,
        research_run=run,
        owner_user_id=user.id,
        name="质量横截面模型",
        version="2026.07",
        as_of=None,
        settings=settings,
        storage=storage,
    )
    second = publish_factor_model_release(
        db,
        research_run=run,
        owner_user_id=user.id,
        name="质量横截面模型",
        version="2026.07",
        as_of=date(2026, 7, 18),
        settings=settings,
        storage=storage,
    )

    assert second.id == first.id
    assert first.model_code.startswith("WQ_RESEARCH_20260718_")
    assert first.normalization == "zscore"
    assert first.universe_size == 3
    assert first.factor_definitions[0]["code"] == "quality_zscore"
    records = list(
        db.scalars(
            select(FactorExposureRecord).where(
                FactorExposureRecord.factor_model_release_id == first.id
            )
        )
    )
    assert len(records) == 3
    available_as_of = max(date(2026, 7, 19), now_china().date())
    resolved = ensure_factor_exposures(
        db,
        instrument=instruments[0],
        as_of=available_as_of,
        factor_codes=["quality_zscore"],
        model_code=first.model_code,
        owner_user_id=user.id,
    )
    assert resolved["quality_zscore"].id == records[0].id
    assert resolved["quality_zscore"].data_lineage["factor_model_release_hash"] == first.source_hash
    portfolio = Portfolio(
        user_id=user.id,
        name="研究因子组合",
        base_currency="CNY",
        status="active",
    )
    db.add(portfolio)
    db.flush()
    budget = create_risk_budget(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        name="质量因子预算",
        effective_from=available_as_of,
        max_portfolio_stress_loss=Decimal("0.25"),
        max_position_stress_contribution=Decimal("0.10"),
        enforce_factor_limits=True,
        factor_model_code=first.model_code,
        factor_exposure_max_age_days=7,
        factor_limits=[
            {
                "factor_code": "quality_zscore",
                "minimum": "-0.5",
                "maximum": "0.5",
            }
        ],
        market_shocks=[{"market": "CN", "shock": "-0.20"}],
        rationale="限制质量因子偏离。",
    )
    assert budget.factor_model_code == first.model_code
    assert budget.factor_limits[0]["factor_code"] == "quality_zscore"
    with pytest.raises(FactorModelReleaseError, match="不可改名或覆盖"):
        publish_factor_model_release(
            db,
            research_run=run,
            owner_user_id=user.id,
            name="试图覆盖已有模型",
            version="v2",
            as_of=date(2026, 7, 18),
            settings=settings,
            storage=storage,
        )


def test_factor_records_are_split_into_formal_artifact() -> None:
    record = {
        "trade_date": "2026-07-18",
        "values": {
            "record_type": "factor_exposure",
            "contract": "wealthquant.factor-exposure-record.v1",
            "factor_code": "quality_zscore",
        },
    }
    payloads = build_result_artifact_payloads(
        "python_backtest",
        {"records": [record]},
    )

    artifact = next(item for item in payloads if item.kind == "factor_exposures")
    assert artifact.row_count == 1
    assert artifact.metadata["contract"] == "wealthquant.factor-exposures.v1"


def test_historical_factor_artifact_builds_formal_return_covariance_model(
    tmp_path: Path,
) -> None:
    db = build_session()
    storage = LocalObjectStorage(str(tmp_path))
    user, run, instruments = seed_approved_factor_run(
        db,
        storage=storage,
        instrument_count=12,
        exposure_date_count=30,
        include_forward_returns=True,
    )

    release = publish_factor_model_release(
        db,
        research_run=run,
        owner_user_id=user.id,
        name="质量因子风险模型",
        version="2026.07",
        as_of=date(2026, 7, 18),
        settings=Settings(artifact_local_root=str(tmp_path)),
        storage=storage,
    )

    assert release.history_start == date(2026, 6, 19)
    assert release.exposure_date_count == 30
    assert release.universe_size == 12
    assert release.factor_risk_status == "ready"
    assert release.factor_return_observation_count == 30
    assert release.factor_return_model_version is not None
    assert release.factor_covariance_model_version is not None
    assert len(release.factor_returns) == 30
    assert release.factor_covariance["quality_zscore"]["quality_zscore"] > 0
    assert release.factor_risk_findings == []
    assert release.regression_weight_scheme == "sqrt-trailing-20-session-amount-v1"
    assert release.industry_control_status == "ready"
    assert release.industry_classification_scheme == "TUSHARE_INDUSTRY"
    assert release.categorical_control_statuses == {
        "country": "not_applicable",
        "fundamental_leverage": "ready",
        "fundamental_profitability": "ready",
        "industry": "ready",
    }
    assert (
        release.categorical_control_schemes["fundamental_profitability"]
        == "POINT_IN_TIME_ROE_BUCKETS_V1"
    )
    assert "control_returns" in release.factor_returns[0]
    assert release.specific_risk_status == "ready"
    assert len(release.annualized_specific_volatility) == 12
    records = list(
        db.scalars(
            select(FactorExposureRecord).where(
                FactorExposureRecord.factor_model_release_id == release.id
            )
        )
    )
    assert len(records) == 360
    portfolio = Portfolio(
        user_id=user.id,
        name="因子风险贡献组合",
        base_currency="CNY",
        status="active",
    )
    db.add(portfolio)
    db.flush()
    budget = create_risk_budget(
        db,
        user_id=user.id,
        portfolio_id=portfolio.id,
        name="正式因子风险预算",
        effective_from=date(2026, 7, 18),
        max_portfolio_stress_loss=Decimal("0.25"),
        max_position_stress_contribution=Decimal("0.10"),
        enforce_factor_limits=True,
        factor_model_code=release.model_code,
        factor_exposure_max_age_days=7,
        factor_limits=[
            {
                "factor_code": "quality_zscore",
                "minimum": "-1",
                "maximum": "1",
            }
        ],
        market_shocks=[{"market": "CN", "shock": "-0.20"}],
        rationale="验证正式因子风险贡献。",
    )
    target = TargetPortfolio(
        user_id=user.id,
        portfolio_id=portfolio.id,
        risk_budget_id=budget.id,
        name="因子风险目标",
        version=1,
        as_of=date(2026, 7, 18),
        status="active",
        source_type="manual",
        cash_target_weight=Decimal("0"),
        input_snapshot={},
    )
    db.add(target)
    db.flush()
    latest_records = {
        record.instrument_id: record for record in records if record.as_of == date(2026, 7, 18)
    }
    for instrument in instruments:
        position = TargetPosition(
            target_portfolio_id=target.id,
            instrument_id=instrument.id,
            market="CN",
            symbol=instrument.symbol,
            currency="CNY",
            target_weight=Decimal("1") / Decimal(len(instruments)),
        )
        db.add(position)
        db.flush()
        exposure_record = latest_records[instrument.id]
        db.add(
            TargetPositionFactorExposure(
                target_position_id=position.id,
                factor_exposure_record_id=exposure_record.id,
                factor_code="quality_zscore",
                model_code=release.model_code,
                exposure=exposure_record.exposure,
            )
        )
    db.flush()
    asset_covariance = {
        instrument.id: {
            other.id: 0.04 if instrument.id == other.id else 0.0 for other in instruments
        }
        for instrument in instruments
    }

    analysis = _build_target_factor_analysis(
        db,
        user_id=user.id,
        target=target,
        covered_instrument_ids=[instrument.id for instrument in instruments],
        asset_covariance=asset_covariance,
        total_equity=1_000_000,
    )

    assert analysis["status"] == "ready"
    assert analysis["factor_model_release_id"] == release.id
    assert analysis["return_observation_count"] == 30
    assert analysis["annualized_volatility"] is not None
    assert len(analysis["contributions"]) == 1
    assert analysis["regression_weight_scheme"] == ("sqrt-trailing-20-session-amount-v1")
    assert analysis["industry_control_status"] == "ready"
    assert analysis["industry_classification_scheme"] == "TUSHARE_INDUSTRY"
    assert analysis["categorical_control_statuses"]["country"] == ("not_applicable")
    assert analysis["categorical_control_statuses"]["fundamental_profitability"] == "ready"
    assert analysis["specific_risk_status"] == "ready"
    assert analysis["specific_annualized_volatility"] is not None
    assert analysis["modeled_annualized_volatility"] is not None
    assert analysis["modeled_annualized_volatility"] >= analysis["annualized_volatility"]
    assert analysis["modeled_explained_variance_ratio"] is not None
    assert len(analysis["specific_contributions"]) == 12

    budget.enforce_factor_limits = False
    disabled_analysis = _build_target_factor_analysis(
        db,
        user_id=user.id,
        target=target,
        covered_instrument_ids=[instrument.id for instrument in instruments],
        asset_covariance=asset_covariance,
        total_equity=1_000_000,
    )
    assert disabled_analysis["status"] == "not_applicable"
    assert disabled_analysis["lineage"]["reason"] == "factor_limits_disabled"


def test_factor_release_requires_approved_research(tmp_path: Path) -> None:
    db = build_session()
    storage = LocalObjectStorage(str(tmp_path))
    user, run, _ = seed_approved_factor_run(db, storage=storage)
    run.review_status = "pending"

    with pytest.raises(FactorModelReleaseError, match="已批准"):
        publish_factor_model_release(
            db,
            research_run=run,
            owner_user_id=user.id,
            name="质量横截面模型",
            version="2026.07",
            as_of=None,
            settings=Settings(artifact_local_root=str(tmp_path)),
            storage=storage,
        )


def test_factor_release_rejects_non_standardized_cross_section(
    tmp_path: Path,
) -> None:
    db = build_session()
    storage = LocalObjectStorage(str(tmp_path))
    user, run, _ = seed_approved_factor_run(
        db,
        storage=storage,
        values=[2.0, 2.0, 2.0],
    )

    with pytest.raises(FactorModelReleaseError, match="横截面均值"):
        publish_factor_model_release(
            db,
            research_run=run,
            owner_user_id=user.id,
            name="错误横截面模型",
            version="2026.07",
            as_of=None,
            settings=Settings(artifact_local_root=str(tmp_path)),
            storage=storage,
        )
