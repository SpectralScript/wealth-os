"""冻结风险、候选取证、平台 Worker 与权限回归。"""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

import app.application.portfolio_risk as risk_application
from app.api.v1.adjustment_proposals import router
from app.core.time import now_china
from app.domain.adjustment_proposals import AdjustmentInput
from app.infrastructure.program_runs.worker import execute_run
from app.models import Account, CashMovement, OrderPlan, Position, Role, Trade
from app.models.adjustment_proposal import AdjustmentProposal
from app.models.program_run import ProgramRunRecord
from tests.test_external_facts import DECIDE, action
from tests.test_portfolio_risk import PATH as RISK_PATH
from tests.test_portfolio_risk import PublicGatewayExecutor, inputs
from tests.test_portfolio_risk import context as context
from tests.test_portfolio_risk import evaluation as evaluation

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/adjustment-proposals"


class AdjustmentExecutor:
    def __init__(self, gateway):
        self.gateway = gateway

    def execute(self, record, pulse):
        pulse()
        value = self.gateway.propose_adjustments(
            AdjustmentInput.model_validate_json(record.input_json)
        )
        return {
            "result": value.model_dump(mode="json"),
            "isolation": {"exit_confirmed": True, "reclaimed": True},
        }


def ledger(database, account):
    with Session(database) as db:
        return (
            db.get(Account, account).cash_balance,
            list(
                db.execute(
                    select(Position.instrument_id, Position.quantity)
                    .where(Position.account_id == account)
                    .order_by(Position.instrument_id)
                )
            ),
            *(
                db.scalar(select(func.count()).select_from(model))
                for model in (CashMovement, OrderPlan, Trade)
            ),
        )


def test_从当前风险生成两个固定候选且保留过期和冲销历史(evaluation, database, monkeypatch):
    _, valuation, batch, scope, _, create_risk = inputs(evaluation)
    ctx, _, gateway, _ = evaluation
    client, actor, _, _ = ctx
    client.app.include_router(router, prefix="/api/v1")
    risk_response = client.post(RISK_PATH, json=create_risk)
    assert risk_response.status_code == 201, risk_response.text
    frozen = risk_response.json()
    risk_path = f"{RISK_PATH}/{frozen['id']}"
    payload = {
        **scope,
        "risk_id": frozen["id"],
        "risk_result_hash": "sha256:" + "0" * 64,
        "policy": {
            "cash_ceiling": "0.95",
            "turnover_ceiling": "0.15",
            "limited_turnover_ceiling": "0.01",
            "linear_cost_bps": "10",
        },
    }
    assert client.post(PATH, json=payload).status_code == 409
    execute_run(
        sessionmaker(database),
        frozen["run_id"],
        PublicGatewayExecutor(gateway),
        worker="test-platform",
    )
    risk = client.get(risk_path, params=scope).json()
    payload["risk_result_hash"] = risk["result_hash"]
    assert risk["decision"] == "review_required"
    assert client.post(PATH, json=payload).status_code == 409
    exception = client.post(
        f"{risk_path}/exceptions",
        params=scope,
        headers={"Idempotency-Key": "s09-sample"},
        json={
            "reason": "允许复核冻结仓位的降风险候选。",
            "duration_days": 1,
            "result_hash": risk["result_hash"],
        },
    ).json()["exception"]
    assert (
        client.post(PATH, json={**payload, "risk_result_hash": "sha256:" + "1" * 64}).status_code
        == 409
    )
    assert (
        client.post(
            PATH,
            json={**payload, "policy": {**payload["policy"], "limited_turnover_ceiling": "0.15"}},
        ).status_code
        == 422
    )

    before = ledger(database, scope["account_id"])
    response = client.post(PATH, json=payload)
    assert response.status_code == 201, response.text
    pending = response.json()
    assert pending["run_status"] == "QUEUED" and pending["result"] is None
    assert pending["evidence"]["risk_exception_id"] == exception["id"]
    assert pending["evidence"]["valuation_hash"] == valuation["valuation_hash"]
    equivalent = {**payload, "policy": {**payload["policy"], "turnover_ceiling": "0.150000"}}
    assert client.post(PATH, json=equivalent).json()["run_id"] == pending["run_id"]
    execute_run(
        sessionmaker(database),
        pending["run_id"],
        AdjustmentExecutor(gateway),
        worker="test-platform",
    )

    detail_path = f"{PATH}/{pending['id']}"
    response = client.get(detail_path, params=scope)
    assert response.status_code == 200, response.text
    detail = response.json()
    assert detail["run_status"] == "SUCCEEDED", detail
    assert (
        detail["eligibility"] == "current"
        and detail["result"]["input_hash"] == pending["input_hash"]
    )
    primary, alternative = detail["result"]["alternatives"]
    assert (
        primary["scenario"] == "minimum_variance"
        and primary["native"]["weights"]["__cash__"] <= 0.95 + 1e-8
    )
    assert (
        0 < primary["native"]["annualized_volatility"] < risk["technical"]["annualized_volatility"]
    )
    assert Decimal(primary["native"]["estimated_cost"]) > 0
    assert alternative["reason_code"] == "no_deterministic_feasible_start"
    assert alternative["native"] is None and alternative["failure_hash"].startswith("sha256:")
    assert ledger(database, scope["account_id"]) == before
    assert client.get(PATH, params=scope).json()["items"][0]["id"] == pending["id"]

    impossible = client.post(
        PATH,
        json={
            **payload,
            "policy": {**payload["policy"], "cash_ceiling": "0.50"},
        },
    )
    assert impossible.status_code == 201, impossible.text
    execute_run(
        sessionmaker(database),
        impossible.json()["run_id"],
        AdjustmentExecutor(gateway),
        worker="test-platform",
    )
    data = client.get(f"{PATH}/{impossible.json()['id']}", params=scope).json()
    assert data["run_status"] == "SUCCEEDED"
    assert [result["reason_code"] for result in data["result"]["alternatives"]] == [
        "upper_bounds_below_budget"
    ] * 2

    actor.roles = [Role(code="viewer")]
    assert client.get(detail_path, params=scope).status_code == 200
    assert client.post(PATH, json=payload).status_code == 403
    actor.roles = [Role(code="admin")]
    now = now_china()
    monkeypatch.setattr(risk_application, "now_china", lambda: now + timedelta(days=2))
    expired = client.get(detail_path, params=scope).json()
    assert expired["eligibility"] == "exception_inactive"
    assert expired["result_hash"] == detail["result_hash"]
    assert client.post(PATH, json=payload).status_code == 409
    assert action(ctx, batch, "reversal", {**DECIDE, "expected_version": 1}).status_code == 200
    stale = client.get(detail_path, params=scope).json()
    assert stale["eligibility"] == "risk_unavailable" and stale["result"] == detail["result"]
    actor.id = "bob"
    assert client.get(detail_path, params=scope).status_code == 404
    assert client.get(PATH, params=scope).status_code == 404
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(AdjustmentProposal)) == 2
        run = db.get(ProgramRunRecord, pending["run_id"])
        assert (
            run is not None and run.result_projection == detail["result"] and not run.persist_result
        )
