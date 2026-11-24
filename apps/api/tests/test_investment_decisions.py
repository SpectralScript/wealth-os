"""本人的决定预览、冻结证据、取代与撤回。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

import app.application.portfolio_risk as risk_application
from app.api.v1.adjustment_proposals import router as proposals_router
from app.api.v1.investment_decisions import router
from app.api.v1.research_projects import router as research_router
from app.application.program_runs import ExecutionNotFoundError
from app.core.time import now_china
from app.domain.research_projects import ResearchResultIdentity
from app.infrastructure.program_runs.worker import execute_run
from app.models import AuditLog, Role
from app.models.investment_decision import Decision
from app.models.program_run import ProgramRunRecord
from tests.test_adjustment_proposals import PATH as PROPOSALS
from tests.test_adjustment_proposals import AdjustmentExecutor, ledger
from tests.test_external_facts import DECIDE, action
from tests.test_portfolio_risk import PATH as RISKS
from tests.test_portfolio_risk import PublicGatewayExecutor, inputs
from tests.test_portfolio_risk import context as context
from tests.test_portfolio_risk import evaluation as evaluation
from tests.test_research_judgments import add_source, evidence, hypothesis, post
from tests.test_research_projects import PATH as RESEARCH
from tests.test_research_projects import create as create_project
from tests.test_research_synthesis import APPROVE, reviewed

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/investment-decisions"


@pytest.fixture
def proposal_case(evaluation, database):
    _, _, batch, scope, _, create_risk = inputs(evaluation)
    ctx, _, gateway, _ = evaluation
    client, actor, _, _ = ctx
    for item in (router, proposals_router, research_router):
        client.app.include_router(item, prefix="/api/v1")
    frozen = client.post(RISKS, json=create_risk)
    assert frozen.status_code == 201, frozen.text
    risk = frozen.json()
    execute_run(
        sessionmaker(database),
        risk["run_id"],
        PublicGatewayExecutor(gateway),
        worker="test-platform",
    )
    risk = client.get(f"{RISKS}/{risk['id']}", params=scope).json()
    approved = client.post(
        f"{RISKS}/{risk['id']}/exceptions",
        params=scope,
        headers={"Idempotency-Key": "s10-risk"},
        json={
            "reason": "仅限固定账本的受控样本。",
            "duration_days": 1,
            "result_hash": risk["result_hash"],
        },
    )
    assert approved.status_code == 200, approved.text
    response = client.post(
        PROPOSALS,
        json={
            **scope,
            "risk_id": risk["id"],
            "risk_result_hash": risk["result_hash"],
            "policy": {
                "cash_ceiling": "0.95",
                "turnover_ceiling": "0.15",
                "limited_turnover_ceiling": "0.01",
                "linear_cost_bps": "10",
            },
        },
    )
    assert response.status_code == 201, response.text
    pending = response.json()
    execute_run(
        sessionmaker(database),
        pending["run_id"],
        AdjustmentExecutor(gateway),
        worker="test-platform",
    )
    return client, actor, scope, batch, ctx, pending


def research_conclusion(client):
    project = create_project(client)["id"]
    base = f"{RESEARCH}/{project}"
    support = add_source(client, base)
    oppose = add_source(client, base, uri="zotero://select/library/items/COUNTER")
    facts = [
        post(client, base + "/evidence", "support", evidence(support["id"])).json()["id"],
        post(
            client,
            base + "/evidence",
            "oppose",
            evidence(oppose["id"], title="反方证据", direction="oppose", category="inference"),
        ).json()["id"],
    ]
    assumed = post(
        client,
        base + "/hypotheses",
        "assumption",
        hypothesis(expires_on="2099-01-01"),
    ).json()["id"]
    response = post(
        client,
        base + "/conclusions",
        "v1",
        {
            "title": "条件式结论",
            "summary": "继续复核渠道改善。",
            "scope": "合成样本",
            "invalidation_condition": "连续两期低于基准。",
            "hypothesis_id": assumed,
            "evidence_ids": facts,
        },
    )
    assert response.status_code == 200, response.text
    conclusion = response.json()["id"]
    reviewed(client, base + f"/conclusions/{conclusion}", APPROVE)
    return project, conclusion, oppose["id"]


def assert_preview(client, sources):
    result = client.post(PATH + "/preview", json=sources)
    assert result.status_code == 200, result.text
    return result.json()


def test_确认冻结证据且取代撤回保留原事实(proposal_case, database, monkeypatch):
    client, actor, scope, _, _, proposal = proposal_case
    project, conclusion, source_to_remove = research_conclusion(client)
    quant_run = str(uuid4())
    calls = []
    artifact = "sha256:" + "5" * 64

    def inspect(db, owner, identifier, verify):
        if identifier != quant_run or owner != "alice":
            raise ExecutionNotFoundError("未找到本人的可用运行。")
        calls.append(verify)
        return ResearchResultIdentity(
            operation="strategy.run",
            artifact_hash=artifact,
            known_at=datetime(2026, 11, 12, tzinfo=UTC),
        )

    monkeypatch.setattr("app.api.v1.research_projects.inspect_result", inspect)
    sources = {
        **scope,
        "proposal_id": proposal["id"],
        "research_project_id": project,
        "research_conclusion_id": conclusion,
        "quant_run_id": quant_run,
    }
    assert (
        client.post(PATH + "/preview", json={**sources, "quant_run_id": str(uuid4())}).status_code
        == 404
    )
    preview = assert_preview(client, sources)
    assert preview["evidence"]["approvable_scenarios"] == ["minimum_variance"]
    assert len(preview["evidence"]["research"]["conclusion"]["evidence"]) == 2
    assert preview["evidence"]["quant"]["artifact_hash"] == artifact
    command = {
        **sources,
        "outcome": "approved",
        "scenario": "minimum_variance",
        "reason": "本人已核对正反证据。",
        "evidence_hash": preview["evidence_hash"],
    }
    artifact = "sha256:" + "6" * 64
    assert post(client, PATH, "stale", command).status_code == 409
    artifact = "sha256:" + "5" * 64
    assert (
        post(client, PATH, "infeasible", {**command, "scenario": "limited_turnover"}).status_code
        == 409
    )
    assert post(client, PATH, "empty-reason", {**command, "reason": ""}).status_code == 422

    baseline = ledger(database, scope["account_id"])
    first = post(client, PATH, "first", command)
    assert first.status_code == 201, first.text
    first = first.json()
    assert first["confirmed_by"] == "alice" and first["evidence"] == preview["evidence"]
    assert True in calls
    assert post(client, PATH, "first", command).json() == first
    assert post(client, PATH, "first", {**command, "reason": "另一理由"}).status_code == 409
    assert post(client, PATH, "second-active", command).status_code == 409
    url = f"{PATH}/{first['id']}"
    actor.roles = [Role(code="viewer")]
    assert client.get(url, params=scope).json() == first
    assert post(client, PATH, "viewer", command).status_code == 403
    actor.roles = [Role(code="admin")]
    actor.id = "bob"
    assert client.get(url, params=scope).status_code == 404
    assert client.post(PATH + "/preview", json=sources).status_code == 404
    actor.id = "alice"

    changed = client.put(
        f"{RESEARCH}/{project}/references/{source_to_remove}/availability",
        json={"available": False},
    )
    assert changed.status_code == 200, changed.text
    assert client.post(PATH + "/preview", json=sources).status_code == 409
    assert client.get(url, params=scope).json() == first

    replacement_sources = {**scope, "proposal_id": proposal["id"]}
    current_preview = assert_preview(client, replacement_sources)
    next_command = {
        **replacement_sources,
        "evidence_hash": current_preview["evidence_hash"],
        "outcome": "deferred",
        "reason": "来源材料不可用，等待下一次核对。",
        "replaces_id": first["id"],
    }
    second = post(client, PATH, "replace", next_command)
    assert second.status_code == 201, second.text
    second = second.json()
    assert second["replaces_id"] == first["id"]
    historic = client.get(url, params=scope).json()
    assert historic["lifecycle"] == "superseded" and historic["replaced_by_id"] == second["id"]
    assert historic["evidence"] == first["evidence"] and historic["reason"] == first["reason"]
    assert post(client, PATH, "stale-replace", next_command).status_code == 409

    withdraw_url = f"{PATH}/{second['id']}/withdrawal"
    exit_command = {"reason": "本次机会关闭。", "evidence_hash": second["evidence_hash"]}
    withdrawn = client.post(
        withdraw_url, params=scope, headers={"Idempotency-Key": "withdraw"}, json=exit_command
    )
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["lifecycle"] == "withdrawn"
    assert withdrawn.json()["evidence"] == second["evidence"]
    assert (
        client.post(
            withdraw_url, params=scope, headers={"Idempotency-Key": "withdraw"}, json=exit_command
        ).json()
        == withdrawn.json()
    )
    assert (
        client.post(
            withdraw_url, params=scope, headers={"Idempotency-Key": "new"}, json=exit_command
        ).status_code
        == 409
    )
    assert ledger(database, scope["account_id"]) == baseline
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(Decision)) == 2
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 2
        assert (
            db.scalar(
                select(func.count()).select_from(AuditLog).where(AuditLog.entity_type == "Decision")
            )
            == 4
        )


def test_账本冲销或限期例外失效时仍可人工拒绝(proposal_case, monkeypatch):
    client, _, scope, batch, ctx, proposal = proposal_case
    sources = {**scope, "proposal_id": proposal["id"]}
    before = assert_preview(client, sources)
    now = now_china()
    monkeypatch.setattr(risk_application, "now_china", lambda: now + timedelta(days=2))
    approval = {
        **sources,
        "evidence_hash": before["evidence_hash"],
        "outcome": "approved",
        "scenario": "minimum_variance",
        "reason": "原风险例外已经到期。",
    }
    assert post(client, PATH, "expired", approval).status_code == 409
    expired = assert_preview(client, sources)
    assert expired["evidence"]["proposal"]["eligibility"] == "exception_inactive"
    assert expired["evidence"]["approvable_scenarios"] == []
    assert action(ctx, batch, "reversal", {**DECIDE, "expected_version": 1}).status_code == 200
    changed = assert_preview(client, sources)
    assert changed["evidence"]["proposal"]["eligibility"] == "risk_unavailable"
    assert (
        changed["evidence"]["proposal"]["result_hash"]
        == before["evidence"]["proposal"]["result_hash"]
    )
    rejected = post(
        client,
        PATH,
        "rejected",
        {
            **sources,
            "evidence_hash": changed["evidence_hash"],
            "outcome": "rejected",
            "reason": "原冻结账本已冲销。",
        },
    )
    assert rejected.status_code == 201, rejected.text
    assert rejected.json()["scenario"] is None


def test_并发重试同一决定只登记一次(proposal_case, database):
    client, _, scope, _, _, proposal = proposal_case
    sources = {**scope, "proposal_id": proposal["id"]}
    preview = assert_preview(client, sources)
    command = {
        **sources,
        "evidence_hash": preview["evidence_hash"],
        "outcome": "deferred",
        "reason": "先等待下一次风险复核。",
    }
    with ThreadPoolExecutor(max_workers=2) as workers:
        requests = [
            workers.submit(post, client, PATH, "same-confirmation", command) for _ in range(2)
        ]
        responses = [request.result() for request in requests]
    assert [item.status_code for item in responses] == [201, 201]
    assert responses[0].json()["id"] == responses[1].json()["id"]
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(Decision)) == 1
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "investment_decision.confirmed")
            )
            == 1
        )
