from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.time import CHINA_TZ
from app.datahub.adapters.stock_research_batch1 import (
    normalize_tushare_etf_tracking_index,
    normalize_tushare_sw_industry_membership,
)
from app.db.base import Base
from app.models import (
    DataItemRecord,
    EtfHoldingSnapshot,
    Exchange,
    Instrument,
    InstrumentClassification,
    Market,
)
from app.services.industry_lookthrough import (
    IndustryLookthroughError,
    resolve_industry_exposure_as_of,
)


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine, autoflush=False, expire_on_commit=False)


def add_record(
    db: Session,
    *,
    data_item_code: str,
    key: dict[str, object],
    values: dict[str, object],
    suffix: str,
) -> DataItemRecord:
    timestamp = datetime(2026, 7, 18, 9, tzinfo=CHINA_TZ)
    record = DataItemRecord(
        data_item_code=data_item_code,
        provider_code="tushare",
        record_key=key,
        key_hash=f"key-{suffix}",
        values=values,
        lineage={},
        source_hash=f"source-{suffix}",
        observed_at=timestamp,
        effective_at=timestamp,
        known_at=timestamp,
        ingested_at=timestamp,
    )
    db.add(record)
    db.flush()
    return record


def test_tushare_etf_tracking_normalizer_requires_explicit_index_code() -> None:
    records = normalize_tushare_etf_tracking_index(
        [
            {
                "ts_code": "510300.SH",
                "name": "沪深300ETF",
                "index_code": "000300.SH",
                "benchmark": "沪深300指数收益率",
            },
            {
                "ts_code": "510500.SH",
                "name": "中证500ETF",
                "benchmark": "中证500指数收益率",
            },
        ]
    )

    assert len(records) == 1
    assert records[0].key == {"instrument_code": "510300.SH"}
    assert records[0].values["index_code"] == "000300.SH"
    assert records[0].lineage["identifier_policy"] == "explicit_index_code_only"


def test_tushare_sw_membership_normalizer_preserves_effective_interval() -> None:
    records = normalize_tushare_sw_industry_membership(
        [
            {
                "ts_code": "600000.SH",
                "l1_code": "801780",
                "l1_name": "银行",
                "l2_code": "851911",
                "l2_name": "国有大型银行",
                "in_date": "20210701",
                "out_date": None,
                "is_new": "Y",
            }
        ]
    )

    assert len(records) == 1
    assert records[0].key == {
        "instrument_code": "600000.SH",
        "in_date": "2021-07-01",
    }
    assert records[0].values["level_1_name"] == "银行"
    assert records[0].effective_at == date(2021, 7, 1)


def test_stock_resolves_sw_data_item_without_rewriting_history() -> None:
    with build_session() as db:
        market = Market(code="CN", name="中国内地", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(code="SSE", name="上海证券交易所", market=market)
        stock = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SH",
            name="银行股",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        db.add_all([market, exchange, stock])
        db.flush()
        record = add_record(
            db,
            data_item_code="cn_sw_industry_membership",
            key={"instrument_code": stock.symbol, "in_date": "2021-07-01"},
            values={
                "out_date": None,
                "level_1_code": "801780",
                "level_1_name": "银行",
            },
            suffix="sw-bank",
        )

        result = resolve_industry_exposure_as_of(
            db,
            instrument=stock,
            scheme="SW",
            level=1,
            as_of=date(2026, 7, 18),
        )

        assert result is not None
        assert result.primary_industry == "银行"
        assert result.exposures == {"银行": Decimal("1")}
        assert result.classification_record_ids == (record.id,)
        assert result.lookthrough["method"] == "data_item_classification"


def test_etf_index_proxy_resolves_fractional_point_in_time_industry_exposure() -> None:
    with build_session() as db:
        market = Market(code="CN", name="中国内地", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(code="SSE", name="上海证券交易所", market=market)
        etf = Instrument(
            market=market,
            exchange=exchange,
            symbol="510300.SH",
            name="沪深300ETF",
            instrument_type="etf",
            lot_size=100,
            tick_size="0.001",
            listing_status="listed",
        )
        bank = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SH",
            name="银行股",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        technology = Instrument(
            market=market,
            exchange=exchange,
            symbol="600001.SH",
            name="科技股",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        db.add_all([market, exchange, etf, bank, technology])
        db.flush()
        timestamp = datetime(2026, 7, 18, 8, tzinfo=CHINA_TZ)
        classifications = [
            InstrumentClassification(
                instrument=instrument,
                scheme="SW",
                level=1,
                code=code,
                name=name,
                provider_code="tushare",
                source_hash=f"classification-{code}".ljust(64, "0"),
                valid_from=date(2026, 7, 1),
                known_at=timestamp,
                ingested_at=timestamp,
            )
            for instrument, code, name in (
                (bank, "801780", "银行"),
                (technology, "801080", "电子"),
            )
        ]
        db.add_all(classifications)
        db.add(
            EtfHoldingSnapshot(
                imported_by_user_id="test-user",
                etf_instrument_id=etf.id,
                provider_code="official_etf_disclosure",
                source_type="creation_redemption_basket",
                source_reference="https://www.sse.com.cn/example",
                source_document_id="pcf-510300-20260718",
                source_file_name="510300-20260718.pcf.csv",
                file_hash="pcf".ljust(64, "0"),
                as_of=date(2026, 7, 18),
                published_at=timestamp,
                status="completed",
                row_count=2,
                resolved_component_count=2,
                total_weight=Decimal("1"),
                resolved_weight_coverage=Decimal("1"),
                lookthrough_eligible=False,
                findings=[],
            )
        )
        tracking = add_record(
            db,
            data_item_code="cn_etf_tracking_index",
            key={"instrument_code": etf.symbol},
            values={"index_code": "000300.SH", "index_name": "沪深300"},
            suffix="tracking",
        )
        first_weight = add_record(
            db,
            data_item_code="cn_index_weights",
            key={
                "index_code": "000300.SH",
                "instrument_code": bank.symbol,
                "trade_date": "2026-07-18",
            },
            values={"weight": "60"},
            suffix="bank",
        )
        second_weight = add_record(
            db,
            data_item_code="cn_index_weights",
            key={
                "index_code": "000300.SH",
                "instrument_code": technology.symbol,
                "trade_date": "2026-07-18",
            },
            values={"weight": "40"},
            suffix="technology",
        )

        result = resolve_industry_exposure_as_of(
            db,
            instrument=etf,
            scheme="SW",
            level=1,
            as_of=date(2026, 7, 18),
        )

        assert result is not None
        assert result.direct_classification is None
        assert result.exposures == {
            "电子": Decimal("0.4"),
            "银行": Decimal("0.6"),
        }
        assert result.lookthrough["method"] == "tracking_index_proxy"
        assert result.lookthrough["tracking_record_id"] == tracking.id
        assert result.lookthrough["weight_record_ids"] == sorted(
            [first_weight.id, second_weight.id]
        )
        assert result.lookthrough["classification_coverage"] == "1"


def test_etf_index_proxy_fails_closed_when_component_classification_is_incomplete() -> None:
    with build_session() as db:
        market = Market(code="CN", name="中国内地", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(code="SSE", name="上海证券交易所", market=market)
        etf = Instrument(
            market=market,
            exchange=exchange,
            symbol="510300.SH",
            name="沪深300ETF",
            instrument_type="etf",
            lot_size=100,
            tick_size="0.001",
            listing_status="listed",
        )
        component = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SH",
            name="未分类成分",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        db.add_all([market, exchange, etf, component])
        db.flush()
        add_record(
            db,
            data_item_code="cn_etf_tracking_index",
            key={"instrument_code": etf.symbol},
            values={"index_code": "000300.SH"},
            suffix="tracking",
        )
        add_record(
            db,
            data_item_code="cn_index_weights",
            key={
                "index_code": "000300.SH",
                "instrument_code": component.symbol,
                "trade_date": "2026-07-18",
            },
            values={"weight": "100"},
            suffix="component",
        )

        with pytest.raises(IndustryLookthroughError, match="覆盖率仅 0.00%"):
            resolve_industry_exposure_as_of(
                db,
                instrument=etf,
                scheme="SW",
                level=1,
                as_of=date(2026, 7, 18),
            )
