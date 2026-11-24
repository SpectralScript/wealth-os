"""用相邻真实源码验收已确认账单的区间绩效、基准及权限。"""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from wealth_quant.data.definitions.observations import observation_specs
from wealth_quant.portfolio import (
    PeriodCashDividend,
    PeriodCashFlow,
    PeriodPriceBenchmark,
    PeriodTrade,
    PortfolioValuationSnapshot,
    evaluate_portfolio_period,
)

from app.api.v1.portfolio_performance import router
from app.application.source_control_contracts import CatalogPrincipal
from app.models import CashMovement, Role
from app.models.program_run import ProgramRunRecord
from tests.test_external_facts import DECIDE, action, upload
from tests.test_external_facts import context as context
from tests.test_portfolio_valuation import PATH as VALUATIONS
from tests.test_portfolio_valuation import command, publish_fixture_version, register_prices
from tests.test_portfolio_valuation import evaluation as evaluation

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/portfolio-performance"
INDEX = "SAMPLE-INDEX"


def register_benchmark(browser, root: Path, owner: str, variant: str, *, label: str | None = None):
    spec = replace(observation_specs()["index_prices"], history_mode="complete")
    rows = [
        {
            "symbol": INDEX,
            "trade_date": date(2026, 1, day),
            "known_at": datetime(2026, 1, day if variant != "late" else day + 1, 8, tzinfo=UTC),
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "previous_close": close,
            "volume": 100.0,
            "turnover": 1000.0,
        }
        for day, close in ((2, 2000.0), (5, 2020.0))
        if day != 5 or variant != "missing"
    ]
    if variant == "late":
        spec = replace(spec, history_mode="current_restated")
    version = publish_fixture_version(root, spec, rows)
    return browser.register(
        CatalogPrincipal(f"user:{owner}", frozenset({"admin"})),
        item_code="cn_index_daily_bars",
        version_id=version,
        label=label or variant,
    )


def run_two_valuations(evaluation):
    ctx, root, _, browser = evaluation
    client, _, selector, _ = ctx
    client.app.include_router(router, prefix="/api/v1")
    prices = register_prices(browser, root, "alice", "complete")
    initial = client.post(VALUATIONS, json=command(ctx, prices))
    assert initial.status_code == 201, initial.text
    batch = upload(ctx)["id"]
    assert action(ctx, batch, "confirmation", DECIDE).status_code == 200
    closing = client.post(VALUATIONS, json=command(ctx, prices))
    assert closing.status_code == 201, closing.text
    return initial.json(), closing.json(), batch, selector


def direct_performance(report, start, end):
    first = PortfolioValuationSnapshot.from_dict(start["valuation"])
    last = PortfolioValuationSnapshot.from_dict(end["valuation"])
    facts = report["facts"]
    benchmark = report["benchmark"]
    dividends = tuple(
        PeriodCashDividend(
            row["instrument_id"],
            last.valued_at,
            Decimal(row["actual_gross_cash"]),
            Decimal(row["actual_tax"]),
        )
        for row in facts["dividends"]
    )
    return evaluate_portfolio_period(
        first,
        last,
        external_flows=tuple(
            PeriodCashFlow(datetime.fromisoformat(row["occurred_at"]), Decimal(row["amount"]))
            for row in facts["cash_flows"]
        ),
        trades=tuple(
            PeriodTrade(
                row["instrument_id"],
                datetime.fromisoformat(row["traded_at"]),
                Decimal(row["quantity"]) * (1 if row["side"] == "buy" else -1),
                Decimal(row["price"]),
                Decimal(row["gross_amount"]),
                Decimal(row["commission"]),
                Decimal(row["tax"]),
                Decimal(row["other_fee"]),
            )
            for row in facts["trades"]
        ),
        dividends=dividends,
        benchmark=PeriodPriceBenchmark(
            INDEX,
            benchmark["version_id"],
            first.valued_at,
            last.valued_at,
            Decimal(benchmark["start"]["close"]),
            Decimal(benchmark["end"]["close"]),
        ),
    ).to_dict()


def test_真实账单区间与公共绩效原值一致且不写账本(evaluation, database):
    start, end, batch, scope = run_two_valuations(evaluation)
    ctx, root, _, browser = evaluation
    client, actor, _, _ = ctx
    reference = register_benchmark(browser, root, "alice", "complete")
    params = {
        **scope,
        "start_valuation_id": start["id"],
        "end_valuation_id": end["id"],
        "benchmark_reference_id": reference,
        "benchmark_symbol": INDEX,
    }
    response = client.get(PATH, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "private, no-store"
    report = response.json()
    assert report["facts"]["batch_id"] == batch
    assert report["result"] == direct_performance(report, start, end)
    assert report["result"]["net_external_flow"] == "20000"
    assert report["result"]["net_pnl"] == "700"
    assert report["result"]["benchmark_price_return"] == "0.01"
    assert report["result"]["portfolio_return"].startswith("0.005675")
    assert report["result"]["gross_dividend"] == "100"
    assert report["result"]["dividend_tax"] == "20"
    assert report["result"]["trading_commission"] == "10"
    assert report["result"]["trading_tax"] == "4.1"
    assert report["result"]["other_trading_fee"] == "0.9"
    assert set(report["result"]["market_and_trade_pnl"].values()) == {"480", "155"}
    assert client.get(PATH, params=params).json() == report
    assert client.get(PATH, params={**params, "start_valuation_id": end["id"]}).status_code == 409
    actor.roles = [Role(code="viewer")]
    assert client.get(PATH, params=params).json() == report
    actor.id = "bob"
    assert client.get(PATH, params=params).status_code == 404
    actor.id = "alice"
    actor.roles = [Role(code="admin")]
    assert action(ctx, batch, "reversal", {**DECIDE, "expected_version": 1}).status_code == 200
    assert client.get(PATH, params=params).status_code == 409
    assert client.get(f"{VALUATIONS}/{end['id']}", params=scope).status_code == 200
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(CashMovement)) == 3
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0


def test_基准缺价晚到及未授权时失败并可恢复(evaluation):
    start, end, _, scope = run_two_valuations(evaluation)
    ctx, root, _, browser = evaluation
    client, _, _, _ = ctx
    base = {
        **scope,
        "start_valuation_id": start["id"],
        "end_valuation_id": end["id"],
        "benchmark_symbol": INDEX,
    }
    for variant, code in (
        ("missing", "performance_benchmark_coverage"),
        ("late", "performance_benchmark_time"),
    ):
        ref = register_benchmark(browser, root, "alice", variant)
        response = client.get(PATH, params={**base, "benchmark_reference_id": ref})
        assert response.status_code == 422, response.text
        assert response.json()["detail"]["code"] == code
    ref = register_benchmark(browser, root, "bob", "complete")
    assert client.get(PATH, params={**base, "benchmark_reference_id": ref}).status_code == 404
    ref = register_benchmark(browser, root, "alice", "complete")
    assert client.get(PATH, params={**base, "benchmark_reference_id": ref}).status_code == 200
