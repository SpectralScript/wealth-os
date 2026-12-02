from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies.data_platform import get_data_platform_principal, get_fixed_data_browser
from app.application.fixed_data import FixedDataBrowser
from app.application.quant_gateway import QuantFixedDataVersion
from app.application.source_control_contracts import CatalogPrincipal
from app.infrastructure.wealth_quant.market_chart import project_chart_rows
from app.main import create_app
from app.models.fixed_data import FixedDataAccessReference


def test固定行情首根使用可见区间前的成交数据计算均线():
    first = date(2026, 9, 1)
    rows = [
        {"trade_date": first + timedelta(days=index), "close": 100,
         "volume": index + 1, "amount": 100 * (index + 1)}
        for index in range(21)
    ]
    page = project_chart_rows(
        rows, visible_start=first + timedelta(days=19), visible_end=first + timedelta(days=20),
    )
    assert len(page) == 1 and page[0].turnover_averages is not None
    assert page[0].turnover_averages.volume == {5: 18, 10: 15.5, 20: 10.5}
    assert page[0].turnover_averages.amount == {5: 1800, 10: 1550, 20: 1050}
    volume_price = page[0].volume_price
    assert volume_price is not None and volume_price.baseline_count == 19
    assert volume_price.relative_volume == pytest.approx(2)
    assert volume_price.volume_percentile is None
    assert {tag.code for tag in volume_price.tags} >= {"expanded", "double"}


def test关键价位按已知历史确定并在跨页收盘后保留原锚点():
    first = date(2026, 9, 1)
    warmup = 16
    prices = [
        *([(100, 100.2, 99.8, 100)] * warmup),
        (100, 102, 98, 100), (101, 104, 99, 102), (100, 106, 99, 105),
        (104, 105, 101, 102), (101, 104, 97, 101), (102, 104, 99, 102),
        (106, 109, 104, 108), (107, 110, 107, 108),
    ]
    days = [first + timedelta(days=i) for i in range(len(prices))]
    rows = [
        {"trade_date": day, "open": opening, "high": high, "low": low, "close": close}
        for day, (opening, high, low, close) in zip(days, prices, strict=True)
    ]
    observing = project_chart_rows(rows, visible_end=days[-1], complete_through=days[-2])
    confirmed = project_chart_rows(rows, visible_end=days[-1], complete_through=days[-1])
    for page, confirm_date in ((observing, None), (confirmed, days[-1])):
        assert page[-1].trade_date == days[-2]
        structure = page[-1].price_structure
        assert structure is not None
        assert structure.bullish_midpoint is not None
        assert structure.bullish_midpoint.body == 102.5
        event = next(event for event in structure.events if event.code == "breakout")
        assert event.level.origin_on == days[warmup + 2]
        assert event.level.known_on == days[warmup + 4]
        assert event.buffer > 0.53
        assert (event.level.price, event.confirmed_on) == (106, confirm_date)


def test固定图表使用可见窗口之后的完整行情确认反包():
    first = date(2026, 9, 1)
    confirming = date(2026, 9, 5)
    prices = [
        (112, 114, 109, 111), (109, 111, 105, 107), (105, 113, 92, 100),
        (99, 109, 96, 106), (110, 115, 108, 114),
    ]
    rows = [
        {
            "trade_date": first + timedelta(days=index), "open": opening,
            "high": high, "low": low, "close": close,
        }
        for index, (opening, high, low, close) in enumerate(prices)
    ]
    before = project_chart_rows(
        rows, visible_end=confirming, complete_through=confirming - timedelta(days=1)
    )
    after = project_chart_rows(rows, visible_end=confirming, complete_through=confirming)
    for result, expected in ((before, None), (after, confirming)):
        assert len(result) == 4
        assert result[-1].trade_date < confirming
        tags = result[-1].candle_patterns
        assert tags is not None
        mark = next(mark for mark in tags if mark.code == "bullish_engulfing")
        assert mark.confirmed_on == expected


@pytest.mark.parametrize(
    ("closes", "last_visible", "step_days", "code"),
    [
        ([*range(100, 113), 111, 110, 108.5, 109, 110, 112], 15, 1, "pullback"),
        (
            [
                *range(100, 113), 115, 118, 115, 112, 110, 112, 115, 125,
                115, 112, 110, 112, 115, 118, 115, 112, 107,
            ],
            14,
            3,
            "head_shoulders_top",
        ),
    ],
)
def test固定版本的历史页只用版本覆盖范围内的后续行情确认趋势(
    closes, last_visible, step_days, code,
):
    browser = Mock(spec=FixedDataBrowser)
    first = date(2026, 9, 1)
    days = [first + timedelta(days=index * step_days) for index in range(len(closes))]
    coverage_end = days[-1]
    browser.describe.side_effect = lambda *_: {
        "business_time_start": first.isoformat(),
        "business_time_end": coverage_end.isoformat(),
    }

    def market_series(_principal, _ref, symbol, start, end, **_options):
        return {
            "reference": {
                "id": "fixed", "item_code": "cn_a_daily_bars", "version_id": "version",
                "label": "合成行情", "shared": False, "registered_at": "2026-10-01T00:00:00Z",
            },
            "symbol": symbol,
            "query_hash": "fixed-query",
            "rows": [
                {"trade_date": day, "close": close}
                for day, close in zip(days, closes, strict=True)
                if start <= day < end
            ],
        }

    browser.market_series.side_effect = market_series
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:viewer", frozenset({"viewer"})
    )
    app.dependency_overrides[get_fixed_data_browser] = lambda: browser
    path = "/api/v1/data/versions/fixed/market-chart/history"
    params = {"symbol": "600000.SH", "period": "day", "before": days[last_visible + 1].isoformat()}
    with TestClient(app) as client:
        observing = client.get(path, params=params).raise_for_status().json()
        coverage_end += timedelta(days=1)
        confirmed = client.get(path, params=params).raise_for_status().json()

    assert browser.market_series.call_args.args[4] == coverage_end
    assert observing["rows"][-1]["trade_date"] == confirmed["rows"][-1]["trade_date"]
    assert confirmed["rows"][-1]["trade_date"] == days[last_visible].isoformat()
    for page, date_confirmed in ((observing, None), (confirmed, days[-1].isoformat())):
        tag = next(mark for mark in page["rows"][-1]["trend_stages"] if mark["code"] == code)
        assert tag["confirmed_on"] == date_confirmed


@pytest.mark.parametrize(
    ("item", "symbol_field", "amount_field", "symbol"),
    [
        ("cn_a_daily_bars", "symbol", "turnover", "600000.SH"),
        ("cn_index_daily_bars", "index_code", "amount", "000300.SH"),
        ("cn_fund_daily_bars", "ts_code", "turnover", "510300.SH"),
    ],
)
def test行情接口按授权固定版本匹配标的并返回同源指标(item, symbol_field, amount_field, symbol):
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    FixedDataAccessReference.__table__.create(engine)
    sessions = sessionmaker(engine)
    with sessions.begin() as session:
        entry = FixedDataAccessReference(
            item_code=item,
            version_id="version",
            label="合成行情",
            owner_subject="user:owner",
        )
        session.add(entry)
        session.flush()
        ref_id = entry.id

    price_fields = ("trade_date", "open", "high", "low", "close", "volume", amount_field)
    gateway = Mock()
    gateway.describe_data_version.return_value = SimpleNamespace(
        fields=(
            SimpleNamespace(name=symbol_field, type="string"),
            *(SimpleNamespace(name=name, type="float") for name in price_fields),
        ),
        primary_key=(symbol_field, "trade_date"),
    )
    gateway.query_data_version.return_value = SimpleNamespace(
        query_hash="fixed-query",
        rows=tuple(
            {
                "trade_date": date(2026, 11, day).isoformat(),
                "open": day + 1,
                "high": day + 2,
                "low": day,
                "close": day + 1,
                "volume": 50,
                amount_field: 200,
            }
            for day in reversed(range(1, 7))
        ),
    )
    principal = CatalogPrincipal("user:viewer", frozenset({"viewer"}))
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: principal
    app.dependency_overrides[get_fixed_data_browser] = lambda: FixedDataBrowser(
        sessions, gateway, "test"
    )
    path = f"/api/v1/data/versions/{ref_id}/market-chart"
    params = {"symbol": symbol.lower(), "start": "2026-11-01", "end": "2026-11-08"}
    with TestClient(app) as client:
        assert client.get(path, params=params).status_code == 404
        gateway.query_data_version.assert_not_called()
        principal = CatalogPrincipal("user:owner", frozenset({"viewer"}))
        assert client.get(path, params={**params, "end": "2028-11-08"}).status_code == 422
        source_rows = gateway.query_data_version.return_value.rows
        gateway.query_data_version.side_effect = lambda request: SimpleNamespace(
            query_hash="fixed-query",
            rows=tuple(
                row
                for row in source_rows
                if request.range_start <= date.fromisoformat(row["trade_date"]) < request.range_end
            ),
        )
        response = client.get(path, params=params)
        query, warmup = [call.args[0] for call in gateway.query_data_version.call_args_list]
        assert warmup.range_start < query.range_start and warmup.range_end == query.range_start
        trend_response = client.get(
            path,
            params={
                **params,
                "start": "2026-11-05",
                "trend_ma": "2,3,5",
                "trend_slopes": "2,3,5",
                "trend_acc": "2,3",
            },
        )
        fields = gateway.describe_data_version.return_value.fields
        gateway.describe_data_version.return_value = QuantFixedDataVersion(
            version_id="version",
            data_name=item,
            kind="standard",
            schema_hash="schema",
            history_mode="append",
            fields=fields,
            primary_key=(symbol_field, "trade_date"),
            business_time_fields=("trade_date",),
            known_at_field="known_at",
            business_time_start="2024-01-01",
            business_time_end="2026-11-07",
            physical_rows=6,
            encoded_bytes=100,
            partition_count=1,
            upstream_versions=(),
            source_names=(),
            recipe_hash="recipe",
            source_identity="source",
        )
        annual = client.get(
            f"{path}/history", params={"symbol": symbol, "period": "year", "before": "2026-12-31"}
        )

    assert response.status_code == 200
    assert query.symbol_field == symbol_field and query.symbols == (symbol,)
    assert query.version_id == "version" and query.columns == price_fields
    points = response.json()["rows"]
    assert points[0]["trade_date"] == "2026-11-01" and points[0]["amount"] == 200
    assert points[0]["candle_patterns"] == [
        {"code": code, "label": label, "status": "confirmed", "confirmed_on": "2026-11-01"}
        for code, label in (
            ("long_upper_shadow", "长上影线"),
            ("long_lower_shadow", "长下影线"),
            ("doji", "十字星"),
        )
    ]
    assert points[0]["sma_5"] is None and points[4]["sma_5"] == 4
    assert points[5]["price_momentum_5"] == pytest.approx(2.5)
    assert trend_response.status_code == 200
    trend_rows = trend_response.json()["rows"]
    assert [row["trade_date"] for row in trend_rows] == ["2026-11-05", "2026-11-06"]
    assert trend_rows[0]["trend"]["moving_averages"] == {"2": 5.5, "3": 5, "5": 4}
    assert trend_rows[0]["trend"]["acceleration"] is not None
    assert 0 < trend_rows[0]["trend"]["regression_r2"]["5"] < 1
    assert trend_rows[0]["trend"]["efficiency_ratio"] == {"2": 1, "3": 1, "5": None}
    assert trend_rows[1]["trend"]["efficiency_ratio"]["5"] == 1
    assert annual.status_code == 200
    assert annual.json()["next_before"] is None
    [annual_bar] = annual.json()["rows"]
    assert annual_bar["trade_date"] == "2026-11-06"
    assert [
        annual_bar[field] for field in ("open", "high", "low", "close", "volume", "amount")
    ] == [2, 8, 1, 7, 300, 1200]
    assert {item["code"] for item in annual_bar["candle_patterns"]} == {"bullish"}
    engine.dispose()
