from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.backtesting.python_runner import PythonDailyBar, PythonResearchSnapshot
from app.core.time import CHINA_TZ
from app.db.base import Base
from app.jobs.types import JobType
from app.models import (
    AdjustmentFactorRecord,
    DataItemRecord,
    DataProviderRecord,
    DataSourceSelection,
    Exchange,
    Instrument,
    InstrumentClassification,
    Market,
)
from app.sandbox.protocol import SandboxResearchInput
from app.services.factor_research_labels import (
    _selected_fundamental_provider,
    attach_factor_forward_returns,
)


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


def test_fundamental_labels_require_an_active_primary_provider() -> None:
    db = build_session()
    fallback_provider = DataProviderRecord(
        code="fallback-provider",
        name="备用数据源",
        provider_type="local",
        config={},
        is_active=True,
    )
    inactive_primary_provider = DataProviderRecord(
        code="inactive-primary-provider",
        name="已停用主数据源",
        provider_type="local",
        config={},
        is_active=False,
    )
    db.add_all([fallback_provider, inactive_primary_provider])
    db.flush()
    db.add_all(
        [
            DataSourceSelection(
                dataset="cn_a_finance_basic",
                market="CN",
                provider_code=fallback_provider.code,
                priority=1,
                is_enabled=True,
                purpose="fallback",
                config={},
            ),
            DataSourceSelection(
                dataset="cn_a_finance_basic",
                market="CN",
                provider_code=inactive_primary_provider.code,
                priority=2,
                is_enabled=True,
                purpose="primary",
                config={},
            ),
        ]
    )
    db.flush()

    assert _selected_fundamental_provider(db) is None

    inactive_primary_provider.is_active = True
    db.flush()

    assert _selected_fundamental_provider(db) == inactive_primary_provider.code


def test_engine_attaches_adjusted_forward_return_and_overwrites_spoofed_label() -> None:
    db = build_session()
    provider = DataProviderRecord(
        code="factor-label-test",
        name="因子标签测试",
        provider_type="local",
        config={},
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
    instrument = Instrument(
        market=market,
        exchange=exchange,
        symbol="600000.SS",
        name="浦发银行",
        instrument_type="stock",
        lot_size=100,
        tick_size="0.01",
        listing_status="listed",
    )
    db.add_all([provider, market, exchange, instrument])
    db.flush()
    classification = InstrumentClassification(
        instrument_id=instrument.id,
        scheme="TUSHARE_INDUSTRY",
        level=1,
        code="BANK",
        name="银行",
        provider_code="tushare",
        source_hash="c" * 64,
        valid_from=date(2020, 1, 1),
        known_at=datetime(2020, 1, 1, tzinfo=CHINA_TZ),
        ingested_at=datetime(2020, 1, 1, tzinfo=CHINA_TZ),
    )
    db.add(classification)
    db.add(
        DataSourceSelection(
            dataset="cn_a_finance_basic",
            market="CN",
            provider_code=provider.code,
            priority=1,
            is_enabled=True,
            purpose="primary",
            config={},
        )
    )
    db.add(
        DataItemRecord(
            data_item_code="cn_a_finance_basic",
            provider_code=provider.code,
            record_key={
                "instrument_code": "600000.SH",
                "period_end": "2026-03-31",
            },
            key_hash="key",
            values={
                "announcement_date": "2026-04-30",
                "roe_percent": "18",
                "debt_to_assets_percent": "65",
            },
            lineage={"provider_api": "fina_indicator"},
            source_hash="sha256:" + "f" * 64,
            observed_at=datetime(2026, 3, 31, tzinfo=CHINA_TZ),
            effective_at=datetime(2026, 3, 31, tzinfo=CHINA_TZ),
            known_at=datetime(2026, 4, 30, 23, tzinfo=CHINA_TZ),
            ingested_at=datetime(2026, 5, 1, tzinfo=CHINA_TZ),
        )
    )
    db.add_all(
        [
            AdjustmentFactorRecord(
                provider_id=provider.id,
                instrument_id=instrument.id,
                market="CN",
                symbol=instrument.symbol,
                trade_date=date(2026, 7, 17),
                adj_factor=Decimal("1"),
                source_hash="1" * 64,
                known_at=datetime(2026, 7, 17, 18, tzinfo=CHINA_TZ),
                ingested_at=datetime(2026, 7, 17, 18, 5, tzinfo=CHINA_TZ),
            ),
            AdjustmentFactorRecord(
                provider_id=provider.id,
                instrument_id=instrument.id,
                market="CN",
                symbol=instrument.symbol,
                trade_date=date(2026, 7, 18),
                adj_factor=Decimal("0.5"),
                source_hash="2" * 64,
                known_at=datetime(2026, 7, 18, 18, tzinfo=CHINA_TZ),
                ingested_at=datetime(2026, 7, 18, 18, 5, tzinfo=CHINA_TZ),
            ),
        ]
    )
    db.flush()
    request = SandboxResearchInput.from_snapshot(
        job_type=JobType.PYTHON_BACKTEST,
        payload={
            "name": "标签测试",
            "market": "CN",
            "symbols": [instrument.symbol],
            "start_date": "2026-07-17",
            "end_date": "2026-07-18",
        },
        snapshot=_snapshot(
            instrument_id=instrument.id,
            symbol=instrument.symbol,
        ),
    )
    result: dict[str, object] = {
        "records": [
            {
                "trade_date": "2026-07-17",
                "values": {
                    "record_type": "factor_exposure",
                    "contract": "wealthquant.factor-exposure-record.v1",
                    "instrument_id": instrument.id,
                    "market": "CN",
                    "symbol": instrument.symbol,
                    "factor_code": "quality",
                    "forward_return": 99,
                },
            }
        ]
    }

    enriched = attach_factor_forward_returns(db, request=request, result=result)

    records = enriched["records"]
    assert isinstance(records, list)
    values = records[0]["values"]
    assert values["forward_return_status"] == "ready"
    assert values["forward_return"] == pytest.approx(0.10)
    assert values["forward_return_date"] == "2026-07-18"
    assert values["forward_return_lineage"]["next_adjustment_factor_source_hash"] == "2" * 64
    assert (
        values["forward_return_lineage"]["adjustment_factor_dataset"][
            "read_mode"
        ]
        == "legacy_hot_projection"
    )
    assert values["regression_weight_status"] == "ready"
    assert values["regression_weight_scheme"].endswith("-v1")
    assert values["regression_weight"] == pytest.approx(100)
    assert values["industry_classification_status"] == "ready"
    assert values["industry_code"] == "BANK"
    assert values["industry_classification_record_id"] == classification.id
    controls = values["categorical_controls"]
    assert controls["country"]["label"] == "CN"
    assert controls["fundamental_profitability"]["label"] == "high"
    assert controls["fundamental_leverage"]["label"] == "medium"
    assert controls["fundamental_profitability"]["lineage"]["period_end"] == "2026-03-31"
    original_records = result["records"]
    assert isinstance(original_records, list)
    assert original_records[0]["values"]["forward_return"] == 99


def test_missing_adjustment_factor_fails_closed_without_fabricating_return() -> None:
    db = build_session()
    request = SandboxResearchInput.from_snapshot(
        job_type=JobType.PYTHON_BACKTEST,
        payload={
            "name": "缺失复权",
            "market": "CN",
            "symbols": ["600000.SS"],
            "start_date": "2026-07-17",
            "end_date": "2026-07-18",
        },
        snapshot=_snapshot(
            instrument_id="instrument-1",
            symbol="600000.SS",
        ),
    )
    result: dict[str, object] = {
        "records": [
            {
                "trade_date": "2026-07-17",
                "values": {
                    "record_type": "factor_exposure",
                    "contract": "wealthquant.factor-exposure-record.v1",
                    "instrument_id": "instrument-1",
                    "market": "CN",
                    "symbol": "600000.SS",
                    "factor_code": "quality",
                },
            }
        ]
    }

    enriched = attach_factor_forward_returns(db, request=request, result=result)

    records = enriched["records"]
    assert isinstance(records, list)
    values = records[0]["values"]
    assert values["forward_return_status"] == "missing_adjustment_factor"
    assert "forward_return" not in values


def _snapshot(*, instrument_id: str, symbol: str) -> PythonResearchSnapshot:
    history = [
        PythonDailyBar(
            instrument_id=instrument_id,
            trade_date=date(2026, 7, 11) + timedelta(days=index),
            open=Decimal("10"),
            high=Decimal("10"),
            low=Decimal("10"),
            close=Decimal("10"),
            volume=1000,
            amount=Decimal("10000"),
        )
        for index in range(6)
    ]
    return PythonResearchSnapshot(
        bars_by_symbol={
            symbol: [
                *history,
                PythonDailyBar(
                    instrument_id=instrument_id,
                    trade_date=date(2026, 7, 17),
                    open=Decimal("10"),
                    high=Decimal("10"),
                    low=Decimal("10"),
                    close=Decimal("10"),
                    volume=100,
                    amount=Decimal("1000"),
                ),
                PythonDailyBar(
                    instrument_id=instrument_id,
                    trade_date=date(2026, 7, 18),
                    open=Decimal("22"),
                    high=Decimal("22"),
                    low=Decimal("22"),
                    close=Decimal("22"),
                    volume=100,
                    amount=Decimal("2200"),
                ),
            ]
        },
        instrument_ids_by_symbol={symbol: instrument_id},
        data_item_records={},
        data_dependencies=[],
    )
