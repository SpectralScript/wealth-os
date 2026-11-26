"""核验已发生的外部成交，复用固定区间归因并保护历史复盘。"""

import csv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from io import StringIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from wealth_quant.data.definitions.market import market_specs
from wealth_quant.data.definitions.observations import observation_specs

import app.application.investment_decisions as decision_application
from app.api.v1.decision_outcomes import router
from app.application.source_control_contracts import CatalogPrincipal
from app.core.time import CHINA_TZ
from app.models import AuditLog, Role
from app.models.decision_outcome import DecisionOutcome, DecisionOutcomeTrade
from app.models.program_run import ProgramRunRecord
from tests.test_adjustment_proposals import ledger
from tests.test_external_facts import CSV, DECIDE, action, upload
from tests.test_investment_decisions import PATH as DECISIONS
from tests.test_investment_decisions import assert_preview
from tests.test_investment_decisions import proposal_case as proposal_case
from tests.test_portfolio_performance import INDEX, direct_performance
from tests.test_portfolio_risk import context as context
from tests.test_portfolio_valuation import PATH as VALUATIONS
from tests.test_portfolio_valuation import evaluation as evaluation
from tests.test_portfolio_valuation import publish_fixture_version

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/decision-outcomes"
CLOSE = date(2026, 1, 7)
CONFIRMED_AT = datetime(2026, 1, 6, 9, tzinfo=CHINA_TZ)


def outcome_statement(*, external_id="s11-confirmed-sell", traded_at=f"{CLOSE}T10:15:00+08:00"):
    lines = list(csv.DictReader(StringIO(CSV)))
    header = list(lines[0])
    initial = [
        row
        for row in lines
        if row["record_date"] == "2026-01-05" and row["record_type"] in {"balance", "position"}
    ]
    balance, stock, etf = initial
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=header)
    writer.writeheader()
    writer.writerows(initial)
    writer.writerows(
        [
            {
                **balance,
                "record_date": str(CLOSE),
                "cash_balance": "118970",
                "available_cash": "118970",
            },
            {
                **stock,
                "record_date": str(CLOSE),
                "quantity": "11",
                "available_quantity": "11",
                "average_cost": "1461.3636",
                "last_price": "1520",
                "market_value": "16720",
            },
            {**etf, "record_date": str(CLOSE)},
            {
                "record_type": "trade",
                "record_date": str(CLOSE),
                "currency": "CNY",
                "external_id": external_id,
                "traded_at": traded_at,
                "market": "CN",
                "symbol": "SAMPLE-CN-STOCK",
                "side": "sell",
                "quantity": "1",
                "price": "1520",
                "commission": "5",
                "tax": "0",
                "other_fee": "0",
            },
        ]
    )
    return output.getvalue()


def outcome_prices(browser, root, owner):
    principal = CatalogPrincipal(f"user:{owner}", frozenset({"admin"}))
    date_rows = [(CLOSE, "SAMPLE-CN-STOCK", 1530.0), (CLOSE, "SAMPLE-CN-ETF", 4.25)]

    def bars(items, *, prices):
        for day, symbol, close in items:
            yield {
                "symbol": symbol,
                "trade_date": day,
                "known_at": datetime(day.year, day.month, day.day, 8, tzinfo=UTC),
                "open": close,
                "high": close,
                "low": close,
                "close": close,
                "previous_close": close,
                "volume": 100.0,
                "turnover": 1000.0,
                **({"exchange": "SYN", "currency": "CNY"} if prices else {}),
            }

    prices = publish_fixture_version(
        root,
        replace(market_specs()["daily_prices"], history_mode="complete"),
        list(bars(date_rows, prices=True)),
        partition_by_time=True,
    )
    index = publish_fixture_version(
        root,
        replace(observation_specs()["index_prices"], history_mode="complete"),
        list(bars([(date(2026, 1, 5), INDEX, 2020.0), (CLOSE, INDEX, 2040.0)], prices=False)),
        partition_by_time=True,
    )
    return (
        browser.register(
            principal, item_code="cn_a_daily_bars", version_id=prices, label="核验日固定收盘"
        ),
        browser.register(
            principal, item_code="cn_index_daily_bars", version_id=index, label="核验区间基准"
        ),
    )


def submit(client, payload, key):
    return client.post(PATH, json=payload, headers={"Idempotency-Key": key})


def preview(client, payload):
    response = client.post(PATH + "/preview", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_固定成交归因复盘与冲销历史(evaluation, proposal_case, database, monkeypatch):
    client, actor, scope, _, ctx, proposal = proposal_case
    _, root, _, browser = evaluation
    client.app.include_router(router, prefix="/api/v1")
    monkeypatch.setattr(decision_application, "now_china", lambda: CONFIRMED_AT)
    decision_sources = {**scope, "proposal_id": proposal["id"]}
    decision = client.post(
        DECISIONS,
        headers={"Idempotency-Key": "s11-decision"},
        json={
            **decision_sources,
            "evidence_hash": assert_preview(client, decision_sources)["evidence_hash"],
            "outcome": "approved",
            "scenario": "minimum_variance",
            "reason": "核对后选择降低波动。",
        },
    )
    assert decision.status_code == 201, decision.text
    decision = decision.json()
    source = {
        **scope,
        "decision_id": decision["id"],
        "decision_evidence_hash": decision["evidence_hash"],
        "trades": [],
    }
    no_exec = preview(client, source)
    receipt = submit(
        client,
        {
            **source,
            "evidence_hash": no_exec["evidence_hash"],
            "status": "not_executed",
            "assessment": "尚未收到成交回执。",
            "review": "等待外部事实。",
            "actions": [],
        },
        "no-exec",
    )
    assert receipt.status_code == 201, receipt.text
    prior = receipt.json()

    pending = upload(ctx, outcome_statement(), key="s11-follow-up")
    assert pending["status"] == "review", pending
    rejected = {
        **source,
        "trades": [{"batch_id": pending["id"], "posting_id": "missing", "row_number": 8}],
    }
    assert client.post(PATH + "/preview", json=rejected).status_code == 409
    confirmed = action(ctx, pending["id"], "confirmation", DECIDE)
    assert confirmed.status_code == 200, confirmed.text
    actual = confirmed.json()
    trade = next(row for row in actual["rows"] if row["record_type"] == "trade")
    posting = actual["postings"][0]["id"]
    links = [{"batch_id": actual["id"], "posting_id": posting, "row_number": trade["row_number"]}]
    assert (
        client.post(
            PATH + "/preview", json={**source, "trades": [{**links[0], "row_number": 2}]}
        ).status_code
        == 409
    )
    assert client.post(PATH + "/preview", json={**source, "trades": links * 2}).status_code == 422

    price, benchmark = outcome_prices(browser, root, "alice")
    valued = client.post(
        VALUATIONS, json={**scope, "checkpoint_id": posting, "price_reference_id": price}
    )
    assert valued.status_code == 201, valued.text
    source.update(
        trades=links,
        actual_valuation_id=valued.json()["id"],
        benchmark={"reference_id": benchmark, "symbol": INDEX},
    )
    no_benchmark = preview(
        client, {**source, "benchmark": {"reference_id": "missing", "symbol": INDEX}}
    )
    assert no_benchmark["evidence"]["attribution"]["state"] == "unavailable"
    view = preview(client, source)
    attribution = view["evidence"]["attribution"]
    assert attribution["state"] == "ready", attribution
    assert attribution["result"]["method"] == "modified_dietz_elapsed_time"
    expected = client.get(
        "/api/v1/portfolio-performance",
        params={
            **scope,
            "start_valuation_id": proposal["valuation_id"],
            "end_valuation_id": valued.json()["id"],
            "benchmark_reference_id": benchmark,
            "benchmark_symbol": INDEX,
        },
    )
    assert expected.status_code == 200, expected.text
    original_valuation = client.get(f"{VALUATIONS}/{proposal['valuation_id']}", params=scope).json()
    direct = direct_performance(expected.json(), original_valuation, valued.json())
    assert attribution["result"] == expected.json()["result"]
    assert attribution["result"]["performance_hash"] == str(direct["performance_hash"])
    assert view["evidence"]["actual_valuation"]["checkpoint_id"] == posting
    assert any(
        row["symbol"] == "SAMPLE-CN-STOCK" and row["actual_weight"]
        for row in view["evidence"]["actual_valuation"]["weights"]
    )
    command = {
        **source,
        "evidence_hash": view["evidence_hash"],
        "status": "partial",
        "assessment": "已核对卖出一股。",
        "difference": "其余仓位未按候选减持。",
        "review": "比较实际与目标权重，跟踪剩余差异。",
        "actions": [{"description": "复核剩余仓位与观察期限。", "due_on": "2027-01-06"}],
        "replaces_id": prior["id"],
    }
    assert submit(client, {**command, "difference": None}, "missing-difference").status_code == 422
    assert submit(client, {**command, "replaces_id": None}, "missing-replace").status_code == 409
    original_ledger = ledger(database, scope["account_id"])
    stored = submit(client, command, "partial")
    assert stored.status_code == 201, stored.text
    stored = stored.json()
    assert stored["evidence"] == view["evidence"] and stored["actions"][0]["owner_id"] == "alice"
    assert submit(client, command, "partial").json() == stored
    assert ledger(database, scope["account_id"]) == original_ledger

    actor.roles = [Role(code="viewer")]
    assert submit(client, command, "viewer").status_code == 403
    url = f"{PATH}/{stored['id']}"
    assert client.get(url, params=scope).status_code == 200
    actor.id = "bob"
    assert client.get(url, params=scope).status_code == 404
    actor.id = "alice"
    actor.roles = [Role(code="admin")]

    assert (
        action(ctx, actual["id"], "reversal", {**DECIDE, "expected_version": 1}).status_code == 200
    )
    historic = client.get(url, params=scope).json()
    assert (
        historic["reversed_posting_ids"] == [posting] and historic["evidence"] == stored["evidence"]
    )
    assert client.post(PATH + "/preview", json=source).status_code == 409
    assert (
        client.get(f"{PATH}/{prior['id']}", params=scope).json()["replaced_by_id"] == stored["id"]
    )
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(DecisionOutcome)) == 2
        assert db.scalar(select(func.count()).select_from(DecisionOutcomeTrade)) == 1
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 2
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.entity_type == "DecisionOutcome")
            )
            == 2
        )


def test_同一成交只归属一个当前核验并允许复核后重新归属(proposal_case, database, monkeypatch):
    client, _, scope, earlier_batch, ctx, proposal = proposal_case
    client.app.include_router(router, prefix="/api/v1")
    clock = [CONFIRMED_AT]
    monkeypatch.setattr(decision_application, "now_china", lambda: clock[0])
    decision_sources = {**scope, "proposal_id": proposal["id"]}
    fixed = assert_preview(client, decision_sources)
    command = {
        **decision_sources,
        "evidence_hash": fixed["evidence_hash"],
        "outcome": "approved",
        "scenario": "minimum_variance",
        "reason": "核对并确认受控历史样本。",
    }
    first = client.post(DECISIONS, json=command, headers={"Idempotency-Key": "first-approved"})
    assert first.status_code == 201, first.text
    clock[0] = CONFIRMED_AT + timedelta(hours=1)
    second = client.post(
        DECISIONS,
        json={**command, "replaces_id": first.json()["id"]},
        headers={"Idempotency-Key": "second-approved"},
    )
    assert second.status_code == 201, second.text
    first, second = first.json(), second.json()
    old = client.get(f"/api/v1/external-facts/{earlier_batch}", params=scope).json()
    old_trade = next(row for row in old["rows"] if row["record_type"] == "trade")
    future = upload(ctx, outcome_statement(), key="follow-up-competing")
    confirmed = action(ctx, future["id"], "confirmation", DECIDE).json()
    current_trade = next(row for row in confirmed["rows"] if row["record_type"] == "trade")
    actual_choice = [
        {
            "batch_id": confirmed["id"],
            "posting_id": confirmed["postings"][0]["id"],
            "row_number": current_trade["row_number"],
        }
    ]

    def source(decision, trades):
        return {
            **scope,
            "decision_id": decision["id"],
            "decision_evidence_hash": decision["evidence_hash"],
            "trades": trades,
        }

    earlier = source(
        second,
        [
            {
                "batch_id": earlier_batch,
                "posting_id": old["postings"][0]["id"],
                "row_number": old_trade["row_number"],
            }
        ],
    )
    assert client.post(PATH + "/preview", json=earlier).status_code == 409
    accepted = source(second, actual_choice)
    confirmed_latest = {
        **accepted,
        "evidence_hash": preview(client, accepted)["evidence_hash"],
        "status": "completed",
        "assessment": "已核对外部成交。",
        "review": "已复核动作范围。",
        "actions": [],
    }
    with ThreadPoolExecutor(max_workers=2) as workers:
        requests = [
            workers.submit(submit, client, confirmed_latest, "same-outcome") for _ in range(2)
        ]
        receipts = [request.result() for request in requests]
    assert [record.status_code for record in receipts] == [201, 201], [
        record.text for record in receipts
    ]
    outcome = receipts[0].json()
    assert outcome["id"] == receipts[1].json()["id"]

    retired = source(first, actual_choice)
    mixed = {
        **retired,
        "evidence_hash": preview(client, retired)["evidence_hash"],
        "assessment": "核对同一笔已发生外部成交。",
        "difference": "原决定取代后才发生。",
        "review": "需核对成交归属和过程差异。",
        "actions": [],
    }
    assert submit(client, {**mixed, "status": "completed"}, "after-retirement").status_code == 409
    assert submit(client, {**mixed, "status": "deviated"}, "double-booked").status_code == 409

    released = source(second, [])
    correction = submit(
        client,
        {
            **released,
            "evidence_hash": preview(client, released)["evidence_hash"],
            "replaces_id": outcome["id"],
            "status": "not_executed",
            "assessment": "成交归属需纠正。",
            "review": "回溯原决定后的偏差。",
            "actions": [],
        },
        "release",
    )
    assert correction.status_code == 201, correction.text
    revised = submit(client, {**mixed, "status": "deviated"}, "correct-owner")
    assert revised.status_code == 201, revised.text
    assert revised.json()["decision_id"] == first["id"]
    historic = client.get(f"{PATH}/{outcome['id']}", params=scope).json()
    assert len(historic["evidence"]["trades"]) == 1 and historic["superseded_at"]
    with Session(database) as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(DecisionOutcomeTrade)
                .where(DecisionOutcomeTrade.released_at.is_(None))
            )
            == 1
        )
