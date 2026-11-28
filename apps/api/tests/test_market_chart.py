from datetime import date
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
from app.main import create_app
from app.models.fixed_data import FixedDataAccessReference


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
        response = client.get(path, params=params)
        query = gateway.query_data_version.call_args.args[0]
        source_rows = gateway.query_data_version.return_value.rows
        gateway.query_data_version.side_effect = lambda request: SimpleNamespace(
            query_hash="fixed-query",
            rows=tuple(
                row
                for row in source_rows
                if request.range_start <= date.fromisoformat(row["trade_date"]) < request.range_end
            ),
        )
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
    engine.dispose()
