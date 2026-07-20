from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import CHINA_TZ
from app.db.base import Base
from app.models import (
    AdjustmentFactorRecord,
    DailyBarRecord,
    DataProviderRecord,
    Exchange,
    FactorExposureRecord,
    Instrument,
    Market,
)
from app.services.factor_exposures import (
    FactorExposureError,
    ensure_factor_exposures,
)


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


def seed_price_history(
    db: Session,
    *,
    missing_adjustment_index: int | None = None,
) -> Instrument:
    market = Market(code="CN", name="A 股", currency="CNY", timezone="Asia/Shanghai")
    exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
    instrument = Instrument(
        market=market,
        exchange=exchange,
        symbol="600000.SS",
        name="点时因子测试证券",
        instrument_type="stock",
        lot_size=100,
        tick_size="0.01",
        listing_status="listed",
    )
    provider = DataProviderRecord(
        code="factor-input",
        name="因子输入源",
        provider_type="test",
        config={},
        is_active=True,
    )
    db.add_all([market, exchange, instrument, provider])
    db.flush()
    first_date = date(2025, 11, 9)
    price = Decimal("10")
    for index in range(253):
        trade_date = first_date + timedelta(days=index)
        known_at = datetime.combine(
            trade_date,
            datetime.min.time(),
            tzinfo=CHINA_TZ,
        )
        db.add(
            DailyBarRecord(
                provider=provider,
                instrument=instrument,
                market="CN",
                symbol=instrument.symbol,
                trade_date=trade_date,
                open=price,
                high=price,
                low=price,
                close=price,
                volume=100000,
                amount=price * 100000,
                created_at=known_at,
            )
        )
        if index != missing_adjustment_index:
            db.add(
                AdjustmentFactorRecord(
                    provider=provider,
                    instrument=instrument,
                    market="CN",
                    symbol=instrument.symbol,
                    trade_date=trade_date,
                    adj_factor=Decimal("1"),
                    source_hash=f"{index:064x}",
                    known_at=known_at,
                    ingested_at=known_at,
                    created_at=known_at,
                )
            )
        price *= Decimal("1.001")
    db.flush()
    return instrument


def seed_beta_history(
    db: Session,
    *,
    observation_count: int = 253,
    omit_oldest_adjustment: bool = False,
) -> tuple[Instrument, Instrument]:
    market = Market(code="CN", name="A 股", currency="CNY", timezone="Asia/Shanghai")
    exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
    asset = Instrument(
        market=market,
        exchange=exchange,
        symbol="600001.SS",
        name="Beta 测试证券",
        instrument_type="stock",
        lot_size=100,
        tick_size="0.01",
        listing_status="listed",
    )
    benchmark = Instrument(
        market=market,
        exchange=exchange,
        symbol="000300.SH",
        name="沪深 300",
        instrument_type="index",
        lot_size=1,
        tick_size="0.01",
        listing_status="listed",
    )
    provider = DataProviderRecord(
        code="beta-input",
        name="Beta 输入源",
        provider_type="test",
        config={},
        is_active=True,
    )
    db.add_all([market, exchange, asset, benchmark, provider])
    db.flush()
    asset_price = Decimal("20")
    benchmark_price = Decimal("10")
    first_date = date(2026, 7, 19) - timedelta(days=observation_count - 1)
    for index in range(observation_count):
        trade_date = first_date + timedelta(days=index)
        known_at = datetime.combine(
            trade_date,
            datetime.min.time(),
            tzinfo=CHINA_TZ,
        )
        for instrument, price, suffix in (
            (asset, asset_price, "a"),
            (benchmark, benchmark_price, "b"),
        ):
            db.add(
                DailyBarRecord(
                    provider=provider,
                    instrument=instrument,
                    market="CN",
                    symbol=instrument.symbol,
                    trade_date=trade_date,
                    open=price,
                    high=price,
                    low=price,
                    close=price,
                    volume=100000,
                    amount=price * 100000,
                    created_at=known_at,
                )
            )
            if not (omit_oldest_adjustment and index == 0):
                db.add(
                    AdjustmentFactorRecord(
                        provider=provider,
                        instrument=instrument,
                        market="CN",
                        symbol=instrument.symbol,
                        trade_date=trade_date,
                        adj_factor=Decimal("1"),
                        source_hash=f"{index:063x}{suffix}",
                        known_at=known_at,
                        ingested_at=known_at,
                        created_at=known_at,
                    )
                )
        benchmark_return = Decimal("0.002") if index % 2 == 0 else Decimal("-0.001")
        benchmark_price *= Decimal("1") + benchmark_return
        asset_price *= Decimal("1") + benchmark_return * Decimal("2")
    db.flush()
    return asset, benchmark


def test_factor_exposures_are_point_in_time_versioned_and_idempotent() -> None:
    with build_session() as db:
        instrument = seed_price_history(db)

        first = ensure_factor_exposures(
            db,
            instrument=instrument,
            as_of=date(2026, 7, 19),
            factor_codes=["realized_volatility_60d", "momentum_12_1"],
        )
        second = ensure_factor_exposures(
            db,
            instrument=instrument,
            as_of=date(2026, 7, 19),
            factor_codes=["momentum_12_1", "realized_volatility_60d"],
        )

        assert set(first) == {"realized_volatility_60d", "momentum_12_1"}
        assert first["momentum_12_1"].exposure > Decimal("0.20")
        assert first["realized_volatility_60d"].exposure < Decimal("0.001")
        assert first["momentum_12_1"].observation_count == 253
        assert first["realized_volatility_60d"].observation_count == 61
        assert first["momentum_12_1"].id == second["momentum_12_1"].id
        assert first["momentum_12_1"].data_lineage["price_field"] == "adjusted_close"
        assert db.scalar(select(func.count(FactorExposureRecord.id))) == 2

        oldest_bar = db.scalar(
            select(DailyBarRecord)
            .where(DailyBarRecord.instrument_id == instrument.id)
            .order_by(DailyBarRecord.trade_date.asc())
        )
        assert oldest_bar is not None
        oldest_bar.close = oldest_bar.close * Decimal("0.99")
        revised = ensure_factor_exposures(
            db,
            instrument=instrument,
            as_of=date(2026, 7, 19),
            factor_codes=["momentum_12_1"],
        )
        assert revised["momentum_12_1"].id != first["momentum_12_1"].id
        assert db.scalar(select(func.count(FactorExposureRecord.id))) == 3


def test_factor_exposures_fail_closed_when_adjustment_factor_is_missing() -> None:
    with build_session() as db:
        instrument = seed_price_history(db, missing_adjustment_index=200)

        with pytest.raises(FactorExposureError, match="点时复权因子"):
            ensure_factor_exposures(
                db,
                instrument=instrument,
                as_of=date(2026, 7, 19),
                factor_codes=["momentum_12_1"],
            )


def test_market_beta_uses_bound_benchmark_and_freezes_its_lineage() -> None:
    with build_session() as db:
        asset, benchmark = seed_beta_history(db)

        records = ensure_factor_exposures(
            db,
            instrument=asset,
            benchmark_instrument=benchmark,
            as_of=date(2026, 7, 19),
            factor_codes=["market_beta_252d"],
        )

        beta = records["market_beta_252d"]
        assert Decimal("1.90") < beta.exposure < Decimal("2.10")
        benchmark_lineage = beta.data_lineage["benchmark"]
        assert isinstance(benchmark_lineage, dict)
        assert benchmark_lineage["instrument_id"] == benchmark.id
        assert benchmark_lineage["symbol"] == "000300.SH"
        assert len(benchmark_lineage["daily_bar_ids"]) == 253


def test_market_beta_requires_formal_policy_benchmark() -> None:
    with build_session() as db:
        asset, _benchmark = seed_beta_history(db)

        with pytest.raises(FactorExposureError, match="投资政策绑定正式绩效基准"):
            ensure_factor_exposures(
                db,
                instrument=asset,
                as_of=date(2026, 7, 19),
                factor_codes=["market_beta_252d"],
            )


def test_market_beta_ignores_unused_candidate_dates_without_adjustments() -> None:
    with build_session() as db:
        asset, benchmark = seed_beta_history(
            db,
            observation_count=300,
            omit_oldest_adjustment=True,
        )

        record = ensure_factor_exposures(
            db,
            instrument=asset,
            benchmark_instrument=benchmark,
            as_of=date(2026, 7, 19),
            factor_codes=["market_beta_252d"],
        )["market_beta_252d"]

        assert Decimal("1.90") < record.exposure < Decimal("2.10")
        assert record.observation_count == 253


def test_legacy_factor_model_cannot_silently_add_market_beta() -> None:
    with build_session() as db:
        asset, benchmark = seed_beta_history(db)

        with pytest.raises(FactorExposureError, match="因子模型不支持"):
            ensure_factor_exposures(
                db,
                instrument=asset,
                benchmark_instrument=benchmark,
                as_of=date(2026, 7, 19),
                factor_codes=["market_beta_252d"],
                model_code="WEALTHQUANT_PRICE_STYLE_V1",
            )
