"""同一账户从研究与量化建议走到正式决定和人工复盘。"""

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

import app.application.investment_decisions as decision_application
from app.infrastructure.program_runs.worker import execute_run
from app.models import AuditLog, Role
from app.models.program_run import ProgramRunRecord
from tests.test_adjustment_proposals import PATH as PROPOSALS
from tests.test_adjustment_proposals import ledger
from tests.test_decision_outcomes import (
    CONFIRMED_AT,
    INDEX,
    outcome_prices,
    outcome_statement,
    preview,
    router,
    submit,
)
from tests.test_decision_outcomes import PATH as OUTCOMES
from tests.test_external_facts import DECIDE, action, upload
from tests.test_investment_decisions import PATH as DECISIONS
from tests.test_investment_decisions import assert_preview, research_conclusion
from tests.test_investment_decisions import proposal_case as proposal_case
from tests.test_portfolio_risk import PATH as RISKS
from tests.test_portfolio_risk import context as context
from tests.test_portfolio_valuation import PATH as VALUATIONS
from tests.test_portfolio_valuation import evaluation as evaluation
from tests.test_research_projects import PATH as RESEARCH

pytest_plugins = ["tests.test_program_run_execution"]


class RejectedQuantInput:
    def execute(self, record, pulse):
        pulse()
        return {"error": "input_invalid", "isolation": {"exit_confirmed": True, "reclaimed": True}}


def test_同一账户可复盘已核验事实并人工推迟失败建议(
    proposal_case, evaluation, database, monkeypatch
):
    client, actor, scope, _, ctx, pending = proposal_case
    _, root, _, browser = evaluation
    client.app.include_router(router, prefix="/api/v1")
    monkeypatch.setattr(decision_application, "now_china", lambda: CONFIRMED_AT)
    project, conclusion, _ = research_conclusion(client)
    sources = {
        **scope,
        "proposal_id": pending["id"],
        "research_project_id": project,
        "research_conclusion_id": conclusion,
    }

    def decide(sources, evidence, key, outcome, scenario=None):
        return client.post(
            DECISIONS,
            json={
                **sources,
                "evidence_hash": evidence["evidence_hash"],
                "outcome": outcome,
                "scenario": scenario,
                "reason": "根据本人可读的研究、估值与风控证据作出人工判断。",
            },
            headers={"Idempotency-Key": key},
        )

    good = assert_preview(client, sources)
    proposal = good["evidence"]["proposal"]
    assert good["evidence"]["research"]["conclusion"]["id"] == conclusion
    assert "minimum_variance" in good["evidence"]["approvable_scenarios"]
    before = ledger(database, scope["account_id"])
    approved = decide(sources, good, "approved", "approved", "minimum_variance")
    assert approved.status_code == 201, approved.text
    approved = approved.json()
    assert approved["evidence"] == good["evidence"]

    response = client.post(
        PROPOSALS,
        json={
            **scope,
            "risk_id": proposal["risk_id"],
            "risk_result_hash": proposal["evidence"]["risk_result_hash"],
            "policy": {**proposal["policy"], "linear_cost_bps": "11"},
        },
    )
    assert response.status_code == 201, response.text
    failed = response.json()
    execute_run(
        sessionmaker(database), failed["run_id"], RejectedQuantInput(), worker="test-platform"
    )
    failure_sources = {**sources, "proposal_id": failed["id"]}
    failure = assert_preview(client, failure_sources)
    assert failure["evidence"]["proposal"]["run_status"] == "FAILED"
    assert failure["evidence"]["proposal"]["result"] is None
    assert failure["evidence"]["approvable_scenarios"] == []
    assert (
        decide(failure_sources, failure, "blocked", "approved", "minimum_variance").status_code
        == 409
    )
    actor.roles = [Role(code="viewer")]
    assert decide(failure_sources, failure, "viewer", "deferred").status_code == 403
    paths = [
        f"{RESEARCH}/{project}",
        f"{VALUATIONS}/{proposal['valuation_id']}",
        f"{RISKS}/{proposal['risk_id']}",
        f"{PROPOSALS}/{failed['id']}",
        f"{DECISIONS}/{approved['id']}",
    ]
    for path in paths:
        assert client.get(path, params=scope).status_code == 200, path

    actor.roles = [Role(code="admin")]
    deferred = decide(failure_sources, failure, "deferred", "deferred")
    assert deferred.status_code == 201, deferred.text
    deferred = deferred.json()
    assert deferred["evidence_hash"] == failure["evidence_hash"]
    assert ledger(database, scope["account_id"]) == before

    pending_batch = upload(ctx, outcome_statement(external_id="s12-sell"), key="s12-follow-up")
    receipt = action(ctx, pending_batch["id"], "confirmation", DECIDE)
    assert receipt.status_code == 200, receipt.text
    batch = receipt.json()
    posting = batch["postings"][0]["id"]
    trade = next(row for row in batch["rows"] if row["record_type"] == "trade")
    price, benchmark = outcome_prices(browser, root, "alice")
    valuation = client.post(
        VALUATIONS, json={**scope, "checkpoint_id": posting, "price_reference_id": price}
    )
    assert valuation.status_code == 201, valuation.text
    outcome_sources = {
        **scope,
        "decision_id": approved["id"],
        "decision_evidence_hash": approved["evidence_hash"],
        "trades": [
            {"batch_id": batch["id"], "posting_id": posting, "row_number": trade["row_number"]}
        ],
        "actual_valuation_id": valuation.json()["id"],
        "benchmark": {"reference_id": benchmark, "symbol": INDEX},
    }
    ready = preview(client, outcome_sources)
    assert ready["evidence"]["attribution"]["state"] == "ready"
    before_review = ledger(database, scope["account_id"])
    manual_sources = {**outcome_sources, "benchmark": {"reference_id": "missing", "symbol": INDEX}}
    unavailable = preview(client, manual_sources)
    assert unavailable["evidence"]["attribution"]["state"] == "unavailable"
    assert unavailable["evidence"]["trades"] == ready["evidence"]["trades"]
    assert unavailable["evidence"]["actual_valuation"] == ready["evidence"]["actual_valuation"]
    review = submit(
        client,
        {
            **manual_sources,
            "evidence_hash": unavailable["evidence_hash"],
            "status": "partial",
            "assessment": "确认账单记录卖出一股。",
            "difference": "仅完成部分调整。",
            "review": "基准不可用，按账单行和估值继续人工核验。",
            "actions": [{"description": "补核区间基准。"}],
        },
        "s12-review",
    )
    assert review.status_code == 201, review.text
    review = review.json()
    assert review["evidence"] == unavailable["evidence"]
    assert ledger(database, scope["account_id"]) == before_review

    actor.id = "bob"
    paths += [
        f"{DECISIONS}/{deferred['id']}",
        f"{OUTCOMES}/{review['id']}",
        f"/api/v1/external-facts/{batch['id']}",
    ]
    for path in paths:
        assert client.get(path, params=scope).status_code == 404, path

    with Session(database) as db:
        run = db.get(ProgramRunRecord, failed["run_id"])
        assert run.status == "FAILED"
        assert run.result_projection is None and run.result_reference is None
        ids = [approved["id"], deferred["id"], review["id"], failed["run_id"]]
        events = db.scalars(select(AuditLog).where(AuditLog.entity_id.in_(ids))).all()
        assert {(event.entity_id, event.action, event.user_id) for event in events} >= {
            (approved["id"], "investment_decision.confirmed", "alice"),
            (deferred["id"], "investment_decision.confirmed", "alice"),
            (review["id"], "decision_outcome.recorded", "alice"),
            (failed["run_id"], "program_run.received", "alice"),
        }
