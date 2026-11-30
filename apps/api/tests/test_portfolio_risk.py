"""同一冻结组合的风险窗口、平台 Worker、阈值及例外。"""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from wealth_quant.data.definitions.market import market_specs
from wealth_quant.risk import calculate_portfolio_risk, estimate_portfolio_close_covariance

import app.application.portfolio_risk as risk_application
from app.api.v1.portfolio_risks import router
from app.application.quant_gateway import QuantRiskRequest
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import now_china
from app.domain.portfolio_risk import PortfolioRiskNative
from app.infrastructure.program_runs.worker import execute_run
from app.models import Role
from app.models.portfolio_risk import PortfolioRiskAssessment, PortfolioRiskException
from app.models.program_run import ProgramRunRecord
from tests.test_external_facts import DECIDE, action
from tests.test_external_facts import context as context
from tests.test_portfolio_performance import run_two_valuations
from tests.test_portfolio_valuation import PRICES, publish_fixture_version
from tests.test_portfolio_valuation import evaluation as evaluation

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/portfolio-risks"
END = date(2026, 1, 5)
DAYS = [END - timedelta(days=i) for i in reversed(range(40))]
OPEN = [day for day in DAYS if day.weekday() < 5]
WINDOW = OPEN[-21:]


def price_history():
    return {
        symbol: {
            day: close
            if day == END
            else round(close * (0.99 + ((index * (factor + 1)) % 7) / 200), 3)
            for index, day in enumerate(OPEN)
        }
        for factor, (symbol, close) in enumerate(PRICES[END].items())
    }


def register_risk_versions(browser, root: Path, owner: str) -> dict[str, str]:
    principal = CatalogPrincipal(f"user:{owner}", frozenset({"admin"}))
    public = market_specs()
    result = {}
    for variant, label in (("price", "完整风险行情"), ("missing", "缺一日行情")):
        rows = [
            {
                "symbol": symbol,
                "trade_date": day,
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "previous_close": close,
                "volume": 100.0,
                "turnover": 1000.0,
                "exchange": "SYN",
                "currency": "CNY",
                "known_at": datetime(day.year, day.month, day.day, 8, tzinfo=UTC),
            }
            for symbol, values in price_history().items()
            for day, close in values.items()
            if variant != "missing" or not (day == WINDOW[2] and symbol.endswith("ETF"))
        ]
        version = publish_fixture_version(
            root,
            replace(public["daily_prices"], history_mode="complete"),
            rows,
            partition_by_time=True,
        )
        result[variant] = browser.register(
            principal,
            item_code="cn_a_daily_bars",
            version_id=version,
            label=label,
        )
    for variant, label in (("calendar", "完整风险日历"), ("gap", "缺一日日历")):
        rows = [
            {
                "calendar_date": day,
                "calendar_id": "synthetic_a_share",
                "market": "mainland_china",
                "exchange": "SYN",
                "security_type": "stock",
                "day_type": "full" if day in OPEN else "closed",
                "is_open": day in OPEN,
                "known_at": datetime(day.year, day.month, day.day, 8, tzinfo=UTC),
            }
            for day in DAYS
            if variant != "gap" or day != WINDOW[3] + timedelta(days=1)
        ]
        version = publish_fixture_version(
            root,
            replace(public["trading_calendar"], history_mode="complete"),
            rows,
            partition_by_time=True,
        )
        result[variant] = browser.register(
            principal,
            item_code="cn_a_trade_calendar",
            version_id=version,
            label=label,
        )
    return result


def inputs(evaluation):
    start, terminal, batch, scope = run_two_valuations(evaluation)
    ctx, root, _, browser = evaluation
    client, _, _, _ = ctx
    client.app.include_router(router, prefix="/api/v1")
    refs = register_risk_versions(browser, root, "alice")
    create = {
        **scope,
        "valuation_id": terminal["id"],
        "price_reference_id": refs["price"],
        "calendar_reference_id": refs["calendar"],
        "limits": {"single_security_weight": "0.10", "annualized_volatility": "0.2"},
    }
    return start, terminal, batch, scope, refs, create


class PublicGatewayExecutor:
    """用同一 Gateway 的真实输出驱动平台 Worker，独立 Chrome 样本走容器。"""

    def __init__(self, gateway):
        self.gateway = gateway

    def execute(self, record, pulse):
        pulse()
        values = json.loads(record.input_json)
        risk = self.gateway.calculate_risk(
            QuantRiskRequest(
                values["covariance"],
                values["weights"],
                values["annualization_factor"],
            )
        )
        result = {
            "daily_variance": risk.daily_variance,
            "annualized_volatility": risk.annualized_volatility,
            "daily_var_95": risk.daily_var_95,
            "daily_expected_shortfall_95": risk.daily_expected_shortfall_95,
            "concentration_hhi": risk.concentration_hhi,
            "variance_contributions": dict(risk.variance_contributions),
        }
        return {"result": result, "isolation": {"exit_confirmed": True, "reclaimed": True}}


def test_固定风险运行超限豁免到期且不改技术结果(evaluation, database, monkeypatch):
    _, terminal, batch, scope, _, create = inputs(evaluation)
    ctx, _, gateway, _ = evaluation
    client, actor, _, _ = ctx
    response = client.post(PATH, json=create)
    assert response.status_code == 201, response.text
    frozen = response.json()
    risk_id, run_id = frozen["id"], frozen["run_id"]
    risk_url = f"{PATH}/{risk_id}"
    assert frozen["coverage"] == "pending" and frozen["decision"] == "blocked"
    assert (
        frozen["technical"] is None
        and frozen["inputs"]["valuation_hash"] == terminal["valuation_hash"]
    )
    assert frozen["inputs"]["history"]["sessions"] == [str(day) for day in WINDOW]
    assert client.post(PATH, json=create).json()["run_id"] == run_id
    assert (
        client.post(
            f"{risk_url}/exceptions",
            params=scope,
            headers={"Idempotency-Key": "blocked"},
            json={"reason": "缺风险结果", "duration_days": 1, "result_hash": "sha256:" + "0" * 64},
        ).status_code
        == 409
    )
    execute_run(
        sessionmaker(database), run_id, PublicGatewayExecutor(gateway), worker="test-platform"
    )
    evidence = client.get(risk_url, params=scope).json()
    assert evidence["coverage"] == "ready" and evidence["decision"] == "review_required", evidence
    assert evidence["breaches"][0]["metric"] == "single_security_weight"
    exposures = {
        asset["symbol"]: asset["instrument_id"] for asset in evidence["inputs"]["exposures"]
    }
    direct = calculate_portfolio_risk(
        estimate_portfolio_close_covariance(
            {
                exposures[symbol]: tuple(prices[day] for day in WINDOW)
                for symbol, prices in price_history().items()
            }
        ),
        {key: float(value) for key, value in terminal["valuation"]["weights"].items()},
    )
    assert evidence["technical"]["annualized_volatility"] == direct.annualized_volatility
    assert evidence["technical"]["variance_contributions"]["__cash__"] == 0
    history = client.get("/api/v1/portfolio-risks", params=scope)
    assert history.status_code == 200
    historical = next(row for row in history.json()["items"] if row["id"] == evidence["id"])
    assert historical["history_metrics"] == evidence["technical"]
    assert historical["history_exposures"] == evidence["inputs"]["exposures"]
    command = {
        "reason": "针对固定仓位核对超限并批准一天例外。",
        "duration_days": 1,
        "result_hash": evidence["result_hash"],
    }
    actor.roles = [Role(code="viewer")]
    assert client.get(risk_url, params=scope).status_code == 200
    assert (
        client.post(
            f"{risk_url}/exceptions",
            params=scope,
            json=command,
            headers={"Idempotency-Key": "manual"},
        ).status_code
        == 403
    )
    actor.roles = [Role(code="admin")]
    granted = client.post(
        f"{risk_url}/exceptions", params=scope, json=command, headers={"Idempotency-Key": "manual"}
    )
    assert granted.status_code == 200, granted.text
    view = granted.json()
    assert view["decision"] == "exception_active"
    assert view["exception"]["approved_by"] == actor.id
    assert view["technical"] == evidence["technical"]
    assert view["result_hash"] == evidence["result_hash"]
    assert view["breaches"] == evidence["breaches"]
    assert (
        client.post(
            f"{risk_url}/exceptions",
            params=scope,
            json=command,
            headers={"Idempotency-Key": "manual"},
        ).json()["exception"]["id"]
        == view["exception"]["id"]
    )
    now = now_china()
    monkeypatch.setattr(risk_application, "now_china", lambda: now + timedelta(days=2))
    assert client.get(risk_url, params=scope).json()["decision"] == "review_required"
    assert action(ctx, batch, "reversal", {**DECIDE, "expected_version": 1}).status_code == 200
    historic = client.get(risk_url, params=scope).json()
    assert historic["decision"] == "blocked" and not historic["is_current"]
    assert historic["technical"] == evidence["technical"]
    actor.id = "bob"
    assert client.get(risk_url, params=scope).status_code == 404
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(PortfolioRiskException)) == 1
        run = db.get(ProgramRunRecord, run_id)
        assert (
            PortfolioRiskNative.model_validate(run.result_projection).model_dump()
            == evidence["technical"]
        )


def test_日历或行情缺失保留暴露但不派发或豁免(evaluation, database):
    _, _, _, scope, refs, create = inputs(evaluation)
    client = evaluation[0][0]
    for overlay, code in (
        ({"price_reference_id": refs["missing"]}, "risk_price_missing"),
        ({"calendar_reference_id": refs["gap"]}, "risk_calendar_missing"),
    ):
        response = client.post(PATH, json={**create, **overlay})
        assert response.status_code == 201, response.text
        result = response.json()
        assert result["coverage"] == "partial" and result["decision"] == "blocked"
        assert result["technical"] is None and result["run_id"] is None
        assert result["inputs"]["blocker"]["code"] == code
        assert len(result["inputs"]["exposures"]) == 3
        assert (
            client.post(
                f"{PATH}/{result['id']}/exceptions",
                params=scope,
                json={"reason": "不完整", "duration_days": 1, "result_hash": "sha256:" + "0" * 64},
                headers={"Idempotency-Key": code},
            ).status_code
            == 409
        )
    assert (
        client.post(PATH, json={**create, "calendar_reference_id": refs["price"]}).status_code
        == 404
    )
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0


def test_并发重复提交复用风险记录和平台运行(evaluation, database):
    _, _, _, _, _, create = inputs(evaluation)
    client = evaluation[0][0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = list(pool.map(lambda _: client.post(PATH, json=create), range(2)))
    assert one.status_code == two.status_code == 201, (one.text, two.text)
    assert one.json()["id"] == two.json()["id"]
    assert one.json()["run_id"] == two.json()["run_id"]
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1
        assert db.scalar(select(func.count()).select_from(PortfolioRiskAssessment)) == 1


def test_组合模拟先否决共同暴露_放宽合成阈值后按约束取整(evaluation, database):
    client = evaluation[0][0]
    client.app.include_router(router, prefix="/api/v1")
    endpoint = f"{PATH}/simulations"
    sample = client.get(f"{endpoint}/example")
    assert sample.status_code == 200, sample.text
    packet = sample.json()
    blocked = client.post(endpoint, json=packet)
    assert blocked.status_code == 200, blocked.text
    result = blocked.json()["result"]
    assert result["mode"] == "cash"
    assert result["maximum_quantity"] == 0
    assert result["exposure"]["theme"]["AI"] == "0.80"
    assert result["position_overlap"]["合成甲"] == {"合成甲": "0.3", "合成行业ETF": "0.15"}
    assert result["gates"][2]["status"] == "veto"
    assert len(result["scenarios"]) == 7
    assert blocked.json()["input_hash"] == client.post(endpoint, json=packet).json()["input_hash"]

    packet["policy"]["theme_limit"] = "0.95"
    ready = client.post(endpoint, json=packet)
    assert ready.status_code == 200, ready.text
    assert ready.json()["input_hash"] != blocked.json()["input_hash"]
    assert ready.json()["result"]["maximum_quantity"] == 400
    assert all(gate["status"] == "pass" for gate in ready.json()["result"]["gates"])
    packet["inputs"]["market_state"] = "veto"
    assert client.post(endpoint, json=packet).json()["result"]["maximum_quantity"] == 0
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(PortfolioRiskAssessment)) == 0
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0


def test_组合模拟引用本人固定估值_历史可用现金不可修改(evaluation):
    opening, terminal, _, scope = run_two_valuations(evaluation)
    client, actor, _, _ = evaluation[0]
    client.app.include_router(router, prefix="/api/v1")
    endpoint = f"{PATH}/simulations"
    seed_early = client.get(
        f"{endpoint}/valuation", params={**scope, "valuation_id": opening["id"]}
    )
    assert seed_early.status_code == 200, seed_early.text
    assert seed_early.json()["available_cash"] == seed_early.json()["opening_cash"]
    params = {**scope, "valuation_id": terminal["id"]}
    response = client.get(f"{endpoint}/valuation", params=params)
    assert response.status_code == 200, response.text
    seed = response.json()
    packet = client.get(f"{endpoint}/example").json()
    packet.update(origin="frozen_valuation", valuation=seed["reference"])
    packet["inputs"].update(
        cutoff=seed["cutoff"],
        opening_cash=seed["opening_cash"],
        available_cash=seed["available_cash"],
        positions=seed["positions"],
        candidate=None,
        expected_sessions=[],
        sessions=[],
    )
    review = client.post(endpoint, json=packet)
    assert review.status_code == 200, review.text
    assert review.json()["valuation_hash"] == terminal["valuation_hash"]
    assert review.json()["result"]["maximum_quantity"] == 0
    packet["inputs"]["available_cash"] = "123"
    assert client.post(endpoint, json=packet).status_code == 409
    actor.id = "bob"
    assert client.get(f"{endpoint}/valuation", params=params).status_code == 404
    assert client.post(endpoint, json=packet).status_code == 404
