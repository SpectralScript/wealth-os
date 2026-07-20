from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.time import CHINA_TZ
from app.db.base import Base
from app.models import (
    AdjustmentFactorRecord,
    DailyBarRecord,
    DataItemRecord,
    DataProviderRecord,
    Exchange,
    Instrument,
    InstrumentClassification,
    Market,
    PerformanceDaily,
    Portfolio,
    User,
)
from app.services.brinson_attribution import (
    _carino_link_active,
    _composition_as_known,
    _covered_day,
    build_brinson_attribution,
)


def build_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


def test_brinson_fachler_daily_effects_reconcile_active_return() -> None:
    result = _covered_day(
        SimpleNamespace(
            performance_date=date(2026, 7, 18),
            return_rate=Decimal("0.08"),
        ),  # type: ignore[arg-type]
        portfolio_by_industry={
            "科技": {"weight": Decimal("0.6"), "return": Decimal("0.10")},
            "金融": {"weight": Decimal("0.3"), "return": Decimal("0.05")},
            "现金": {"weight": Decimal("0.1"), "return": Decimal("0.05")},
        },
        benchmark_by_industry={
            "科技": {"weight": Decimal("0.4"), "return": Decimal("0.08")},
            "金融": {"weight": Decimal("0.6"), "return": Decimal("0.04")},
        },
        benchmark_return=Decimal("0.056"),
        composition_date=date(2026, 6, 30),
    )

    assert result["active_return"] == Decimal("0.024")
    assert (
        result["allocation_effect"]
        + result["selection_effect"]
        + result["interaction_effect"]
        + result["residual_effect"]
        == result["active_return"]
    )


def test_carino_linked_brinson_effects_reconcile_period_active_return() -> None:
    rows = [
        {
            **_covered_day(
                SimpleNamespace(
                    performance_date=date(2026, 7, 18),
                    return_rate=Decimal("0.10"),
                ),  # type: ignore[arg-type]
                portfolio_by_industry={
                    "科技": {"weight": Decimal("1"), "return": Decimal("0.10")}
                },
                benchmark_by_industry={
                    "科技": {"weight": Decimal("1"), "return": Decimal("0.05")}
                },
                benchmark_return=Decimal("0.05"),
                composition_date=date(2026, 6, 30),
            )
        },
        {
            **_covered_day(
                SimpleNamespace(
                    performance_date=date(2026, 7, 19),
                    return_rate=Decimal("-0.02"),
                ),  # type: ignore[arg-type]
                portfolio_by_industry={
                    "科技": {"weight": Decimal("1"), "return": Decimal("-0.02")}
                },
                benchmark_by_industry={
                    "科技": {"weight": Decimal("1"), "return": Decimal("0.01")}
                },
                benchmark_return=Decimal("0.01"),
                composition_date=date(2026, 6, 30),
            ),
        },
    ]

    linked = _carino_link_active(rows)

    assert abs(
        linked["allocation"]
        + linked["selection"]
        + linked["interaction"]
        + linked["residual"]
        - linked["active_return"]
    ) < Decimal("0.0000000001")


def test_index_composition_uses_only_version_known_by_daily_cutoff() -> None:
    cutoff = datetime(2026, 7, 18, 23, 59, tzinfo=CHINA_TZ)
    original = SimpleNamespace(
        id="original",
        known_at=datetime(2026, 7, 18, 8, tzinfo=CHINA_TZ),
        record_key={"instrument_code": "600000.SH"},
    )
    revision = SimpleNamespace(
        id="revision",
        known_at=datetime(2026, 7, 19, 8, tzinfo=CHINA_TZ),
        record_key={"instrument_code": "600000.SH"},
    )

    selected = _composition_as_known(  # type: ignore[arg-type]
        [original, revision],
        knowledge_cutoff=cutoff,
    )

    assert [record.id for record in selected] == ["original"]


def test_brinson_attribution_builds_from_formal_point_in_time_evidence() -> None:
    performance_date = date(2026, 7, 18)
    previous_date = date(2026, 7, 17)
    known_at = datetime(2026, 7, 18, 8, tzinfo=CHINA_TZ)
    previous_known_at = datetime(2026, 7, 17, 18, tzinfo=CHINA_TZ)
    with build_session() as db:
        user = User(
            email="brinson@example.com",
            display_name="Brinson 用户",
            password_hash="hashed-password",
        )
        portfolio = Portfolio(
            user=user,
            name="Brinson 组合",
            base_currency="CNY",
            status="active",
        )
        market = Market(
            code="CN",
            name="中国内地",
            currency="CNY",
            timezone="Asia/Shanghai",
        )
        exchange = Exchange(market=market, code="SSE", name="上海证券交易所")
        bank = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SH",
            name="浦发银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        technology = Instrument(
            market=market,
            exchange=exchange,
            symbol="000001.SZ",
            name="平安银行",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        provider = DataProviderRecord(
            code="tushare",
            name="TuShare",
            provider_type="api",
            config={},
            is_active=True,
        )
        db.add_all(
            [user, portfolio, market, exchange, bank, technology, provider]
        )
        db.flush()

        for instrument, industry, code in (
            (bank, "银行", "BANK"),
            (technology, "科技", "TECH"),
        ):
            db.add(
                InstrumentClassification(
                    instrument_id=instrument.id,
                    scheme="TUSHARE_INDUSTRY",
                    level=1,
                    code=code,
                    name=industry,
                    provider_code="tushare",
                    source_hash=f"classification-{code}".ljust(64, "0")[:64],
                    valid_from=date(2020, 1, 1),
                    known_at=previous_known_at,
                    ingested_at=previous_known_at,
                )
            )

        for instrument, previous_close, current_close in (
            (bank, Decimal("10"), Decimal("10.8")),
            (technology, Decimal("20"), Decimal("20.8")),
        ):
            for trade_date, close, timestamp in (
                (previous_date, previous_close, previous_known_at),
                (performance_date, current_close, known_at),
            ):
                db.add(
                    DailyBarRecord(
                        provider=provider,
                        instrument=instrument,
                        market="CN",
                        symbol=instrument.symbol,
                        trade_date=trade_date,
                        open=close,
                        high=close,
                        low=close,
                        close=close,
                        volume=10000,
                        amount=close * 10000,
                        created_at=timestamp,
                    )
                )
                db.add(
                    AdjustmentFactorRecord(
                        provider=provider,
                        instrument=instrument,
                        market="CN",
                        symbol=instrument.symbol,
                        trade_date=trade_date,
                        adj_factor=Decimal("1"),
                        source_hash=(
                            f"{instrument.symbol}-{trade_date.isoformat()}"
                        ).ljust(64, "0")[:64],
                        known_at=timestamp,
                        ingested_at=timestamp,
                        created_at=timestamp,
                    )
                )

        for instrument, weight in (
            (bank, Decimal("60")),
            (technology, Decimal("40")),
        ):
            source_hash = f"weight-{instrument.symbol}"
            db.add(
                DataItemRecord(
                    data_item_code="cn_index_weights",
                    provider_code="tushare",
                    record_key={
                        "index_code": "000300.SH",
                        "instrument_code": instrument.symbol,
                        "trade_date": performance_date.isoformat(),
                    },
                    key_hash=source_hash,
                    values={"weight": str(weight)},
                    lineage={"provider_api": "index_weight"},
                    source_hash=source_hash,
                    observed_at=known_at,
                    effective_at=known_at,
                    known_at=known_at,
                    ingested_at=known_at,
                )
            )
        db.flush()
        classification_ids = {
            item.instrument_id: item.id
            for item in db.query(InstrumentClassification).all()
        }
        performance = PerformanceDaily(
            portfolio=portfolio,
            performance_date=performance_date,
            attribution_type="total",
            status="ready",
            model_version="close-to-close-lot-ledger-v7",
            input_hash="brinson-performance",
            generation=1,
            beginning_equity=Decimal("100"),
            ending_equity=Decimal("108"),
            cash_flow=Decimal("0"),
            realized_pnl=Decimal("0"),
            unrealized_pnl=Decimal("8"),
            fee=Decimal("0"),
            return_rate=Decimal("0.08"),
            attribution={
                "by_instrument": [
                    {
                        "instrument_id": bank.id,
                        "industry": "银行",
                        "industry_classification_scheme": "TUSHARE_INDUSTRY",
                        "industry_classification_record_id": classification_ids[bank.id],
                        "beginning_market_value": "60",
                        "net_pnl": "6",
                    },
                    {
                        "instrument_id": technology.id,
                        "industry": "科技",
                        "industry_classification_scheme": "TUSHARE_INDUSTRY",
                        "industry_classification_record_id": (
                            classification_ids[technology.id]
                        ),
                        "beginning_market_value": "30",
                        "net_pnl": "1.5",
                    },
                ]
            },
            data_lineage={},
        )
        db.add(performance)
        db.flush()

        result = build_brinson_attribution(
            db,
            performance_items=[performance],
            benchmark_symbol="000300.SH",
            benchmark_daily_returns={performance_date: Decimal("0.064")},
        )

        assert result["status"] == "ready"
        assert result["coverage_ratio"] == Decimal("1.00000000")
        assert result["benchmark_return"] == Decimal("0.06400000")
        assert result["active_return"] == Decimal("0.01600000")
        assert result["reconciliation_difference"] == Decimal("0")
        assert len(result["industry_contributions"]) == 3
        lineage = result["data_lineage"]
        assert isinstance(lineage, dict)
        assert len(lineage["composition_record_ids"]) == 2
        assert len(lineage["daily_bar_ids"]) == 4
        assert len(lineage["adjustment_factor_ids"]) == 4
        assert len(lineage["classification_record_ids"]) == 2
