"""核对策略复核与既有策略登记、研究结论及来源授权的业务闭环。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.research_projects import Projects, research_judgments
from app.api.v1.strategy_versions import router
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.research_judgments import ResearchJudgments
from app.core.config import get_settings
from app.domain.research_projects import ResearchResultIdentity
from app.domain.research_validation import ResearchBacktestTrace
from app.domain.risk_execution import content_hash
from app.domain.strategy_certification import StrategyCertificationRead
from app.domain.strategy_evidence import EDGE_LAYERS, STAGES
from app.domain.strategy_routing import ResearchReturnDistribution
from app.models import AuditLog, ProgramRunRecord, Role, StrategyEvidenceReview
from app.models.research_judgment import ResearchHypothesis
from app.models.research_synthesis import ResearchConclusion
from app.schemas.market_regime_v5 import MarketRegimeV5Read
from tests.test_market_environment import _snapshot
from tests.test_research_judgments import evidence, hypothesis, post
from tests.test_research_projects import case  # noqa: F401
from tests.test_research_synthesis import APPROVE, reviewed, synthesis  # noqa: F401
from tests.test_strategy_versions import installed  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]
VERSIONS = "/api/v1/strategy-versions"


@pytest.fixture
def assessment(synthesis, installed, database, monkeypatch):  # noqa: F811
    client, actor, project, draft, _, _, other, run_id, observation, clock = synthesis
    packages, _, receipt = installed
    monkeypatch.setattr(get_settings(), "strategy_package_root", packages.root)
    client.app.include_router(router, prefix="/api/v1")
    version = client.post(VERSIONS, json={"artifact_id": receipt.artifact_id})
    assert version.status_code == 200, version.json()
    version_id = version.json()["id"]
    url = f"{VERSIONS}/{version_id}/evidence-review"

    def clocked_judgments(projects: Projects) -> ResearchJudgments:
        return ResearchJudgments(projects, lambda: clock[0])

    client.app.dependency_overrides[research_judgments] = clocked_judgments
    params = "sha256:" + content_hash(receipt.package.parameter_defaults)
    traces = {}

    def inspect(_db, owner, identifier, verify):
        if owner != "alice":
            raise ExecutionNotFoundError("未找到本人运行。")
        if identifier == run_id:
            if not observation["allowed"]:
                raise ExecutionForbiddenError("运行已撤权。")
            observation["calls"].append(verify)
            return ResearchResultIdentity(
                operation="factor.evaluate", artifact_hash=observation["digest"], known_at=clock[0]
            )
        if identifier not in traces:
            raise ExecutionNotFoundError("未找到样本运行。")
        return ResearchResultIdentity(
            operation="backtest.fixed",
            artifact_hash=receipt.artifact_id,
            known_at=clock[0],
            backtest=traces[identifier] if verify else None,
        )

    monkeypatch.setattr("app.api.v1.research_projects.inspect_result", inspect)

    def link_result(identifier, stage):
        reference = client.post(
            project + "/references", json={"kind": "quant", "title": stage, "run_id": identifier}
        )
        assert reference.status_code == 200, reference.json()
        quant = post(client, project + "/evidence", identifier, evidence(reference.json()["id"]))
        assert quant.status_code == 200, quant.json()
        return quant.json()["id"]

    case_periods = {
        "execution_backtest": ("2026-11-04", "2026-11-06", None),
        "out_of_sample": ("2026-11-10", "2026-11-12", "2026-11-09"),
        "forward_validation": ("2026-11-27", "2026-11-30", None),
    }
    plans = {}
    for stage, (start, end, training) in case_periods.items():
        if stage == "execution_backtest":
            continue
        mode = "forward" if stage == "forward_validation" else stage
        saved = post(
            client,
            project + "/hypotheses",
            f"plan-{stage}",
            hypothesis(
                expires_on="2099-01-01",
                validation_plan={
                    "mode": mode,
                    "strategy_version_id": version_id,
                    "start": start,
                    "end": end,
                    "training_end": training,
                    "benchmark": "同会话的简单对照。",
                },
            ),
        )
        assert saved.status_code == 200, saved.json()
        plans[stage] = saved.json()["id"]
    clock[0] = datetime(2026, 12, 1, tzinfo=UTC)
    evidence_ids = {"independent_replication": link_result(run_id, "固定因子评估夹具")}
    for stage, (start, end, _) in case_periods.items():
        identifier = str(uuid4())
        with Session(database) as db, db.begin():
            db.add(
                ProgramRunRecord(
                    id=identifier,
                    owner_user_id="alice",
                    idempotency_key=stage,
                    request_hash="3" * 64,
                    fingerprint="4" * 64,
                    status="SUCCEEDED",
                    lock_version=1,
                    input_json="{}",
                    environment_json="{}",
                    snapshot={},
                    created_at=clock[0],
                )
            )
        completed = (
            "2026-11-27T00:00:00+00:00"
            if stage == "forward_validation"
            else "2026-11-25T00:00:00+00:00"
        )
        traces[identifier] = ResearchBacktestTrace.model_validate(
            {
                "strategy_version_id": version_id,
                "strategy_artifact_id": receipt.artifact_id,
                "parameters_hash": params,
                "market_policy": "archived_sse_main_v1",
                "start": start,
                "end": end,
                "strategy_run_created_at": completed,
                "strategy_run_finished_at": completed,
                "signal_generated_at": f"{start}T00:00:00+00:00",
                "first_session_open_at": f"{start}T01:30:00+00:00",
            }
        )
        evidence_ids[stage] = link_result(identifier, stage)
    observation["traces"] = traces

    checks = []
    for stage in STAGES:
        levels = {
            "independent_replication": "factor_study",
            "execution_backtest": "strategy_backtest",
        }
        body = {
            **draft,
            "title": f"验证结论 {stage}",
            "hypothesis_id": plans.get(stage, draft["hypothesis_id"]),
            "evidence_ids": [evidence_ids[stage], draft["evidence_ids"][1]],
            "evidence_level": levels.get(stage, "out_of_sample_forward"),
        }
        conclusion = post(client, project + "/conclusions", stage, body)
        assert conclusion.status_code == 200, conclusion.json()
        conclusion_id = conclusion.json()["id"]
        checks.append({"stage": stage, "conclusion_id": conclusion_id, "outcome": "passed"})
        reviewed(client, f"{project}/conclusions/{conclusion_id}", APPROVE)

    command = {
        "family": "sector_etf_rotation",
        "project_id": project.rsplit("/", 1)[-1],
        "checks": checks,
        "edge_hypothesis": {
            "revenue_source": "industry_selection",
            "conditions": {
                "universe": "冻结行业 ETF 名单。",
                "market_environment": "合成样本环境。",
                "signal": "使用决策时点可知的信号。",
                "execution": "按预设规则确认模拟成交。",
                "holding_and_exit": "固定持有及退出口径。",
                "costs_and_constraints": "纳入费用与涨跌停约束。",
            },
            "benchmark": "同币种、同行情会话的行业基准。",
            "checks": [
                {"layer": layer, "conclusion_id": item["conclusion_id"], "outcome": "passed"}
                for layer, item in zip(EDGE_LAYERS, checks, strict=True)
            ],
        },
        "disposition": "candidate",
        "reason": "仅供业务流程测试的四项验证。",
        "expected_revision": 0,
    }
    return client, actor, url, project, other, observation, command


def test_证据准入重验来源并保留人工复核历史(assessment, database):
    client, actor, url, project, other, observation, command = assessment
    empty = client.get(url).json()
    assert empty["status"] == "unreviewed" and empty["current"] is None
    assert [item["stage"] for item in empty["stages"]] == list(STAGES)
    assert [item["layer"] for item in empty["edge_layers"]] == list(EDGE_LAYERS)
    assert client.put(url, json={**command, "edge_hypothesis": None}).status_code == 409
    edge = command["edge_hypothesis"]
    assert (
        client.put(url, json={**command, "edge_hypothesis": {**edge, "checks": []}}).status_code
        == 409
    )
    assert (
        client.put(
            url,
            json={**command, "edge_hypothesis": {**edge, "revenue_source": "trend_persistence"}},
        ).status_code
        == 422
    )
    assert (
        client.put(
            url,
            json={
                **command,
                "edge_hypothesis": {
                    **edge,
                    "checks": [
                        edge["checks"][0],
                        {**edge["checks"][1], "conclusion_id": edge["checks"][0]["conclusion_id"]},
                    ],
                },
            },
        ).status_code
        == 422
    )
    assert client.put(url, json={**command, "checks": command["checks"][:3]}).status_code == 409
    assert client.put(url, json={**command, "checks": command["checks"][:1] * 2}).status_code == 422
    failing = [{**command["checks"][0], "outcome": "failed"}, *command["checks"][1:]]
    assert client.put(url, json={**command, "checks": failing}).status_code == 409

    observed = client.put(url, json={**command, "checks": failing, "disposition": "observe"})
    assert observed.status_code == 200, observed.json()
    assert observed.json()["stages"][0]["outcome"] == "failed"
    assert client.put(url, json=command).status_code == 409
    rejected = client.put(url, json={**command, "expected_revision": 1})
    assert rejected.status_code == 409 and "预注册" in rejected.text
    accepted = {**command, "expected_revision": 1, "disposition": "observe"}
    observation["calls"].clear()
    saved = client.put(url, json=accepted)
    assert saved.status_code == 200, saved.json()
    dossier = saved.json()
    assert dossier["status"] == "observe"
    assert dossier["certification"]["level"] == "L0"
    assert {item["outcome"] for item in dossier["edge_layers"]} == {"passed"}
    assert dossier["current"]["revision"] == 2
    assert abs(
        datetime.now(UTC) - datetime.fromisoformat(dossier["current"]["recorded_at"])
    ) < timedelta(minutes=1)
    assert dossier["current"]["findings"][0]["evidence_ids"]
    assert dossier["history"][0] == observed.json()["current"]
    assert observation["calls"] == [True]
    replay = {**accepted, "checks": list(reversed(accepted["checks"]))}
    assert client.put(url, json=replay).json() == dossier

    observation["digest"] = "sha256:" + "e" * 64
    blocked = client.get(url).json()
    assert blocked["status"] == "observe"
    assert blocked["stages"][0]["outcome"] == "unavailable"
    assert blocked["edge_layers"][0]["outcome"] == "unavailable"
    assert blocked["current"] == dossier["current"]
    assert (
        client.put(
            url,
            json={
                **accepted,
                "expected_revision": 2,
                "reason": "来源变更",
                "disposition": "candidate",
            },
        ).status_code
        == 409
    )
    observation["digest"] = "sha256:" + "a" * 64
    assert client.get(url).json()["stages"][0]["outcome"] == "passed"

    revoke = client.put(f"{project}/references/{other['id']}/withdrawal")
    assert revoke.status_code == 200, revoke.json()
    assert {item["outcome"] for item in client.get(url).json()["stages"]} == {"unavailable"}
    actor.roles = [Role(code="viewer")]
    assert client.get(url).json()["can_review"] is False
    assert client.put(url, json=accepted).status_code == 403
    actor.roles = [Role(code="researcher")]
    actor.id = "bob"
    assert client.get(url).status_code == 404
    assert client.put(url, json=accepted).status_code == 404
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(StrategyEvidenceReview)) == 2
        assert (
            db.scalar(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.action == "strategy_evidence.reviewed")
            )
            == 2
        )


def test_跨项目结论拒绝并发更新仅保存一次(assessment):
    client, _, url, _, _, _, command = assessment
    other = post(
        client,
        "/api/v1/research-projects",
        "other",
        {
            "title": "其他项目",
            "focus": "其他样本",
            "question": "证据是否属于同一研究项目？",
        },
    )
    assert other.status_code == 200, other.json()
    assert client.put(url, json={**command, "project_id": other.json()["id"]}).status_code == 404
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(
            pool.map(
                lambda reason: client.put(
                    url, json={**command, "reason": reason, "disposition": "observe"}
                ),
                ("并行复核一", "并行复核二"),
            )
        )
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert client.get(url).json()["current"]["revision"] == 1


def test_旧候选保留处置历史并等待补齐交易假设(assessment, database):
    client, _, url, _, _, _, command = assessment
    legacy = {key: value for key, value in command.items() if key != "edge_hypothesis"}
    saved = client.put(url, json={**legacy, "disposition": "observe"})
    assert saved.status_code == 200, saved.json()
    with Session(database) as db, db.begin():
        row = db.scalars(select(StrategyEvidenceReview)).one()
        row.assessment = {**row.assessment, "disposition": "candidate"}
    reopened = client.get(url).json()
    assert reopened["status"] == "candidate_blocked"
    assert reopened["current"]["assessment"]["disposition"] == "candidate"
    assert {item["outcome"] for item in reopened["edge_layers"]} == {"missing"}
    assert client.put(url, json={**command, "expected_revision": 1}).status_code == 409
    repaired = client.put(url, json={**command, "expected_revision": 1, "disposition": "observe"})
    assert repaired.status_code == 200, repaired.json()
    assert repaired.json()["status"] == "observe"
    assert repaired.json()["history"][0] == reopened["current"]


def test_合成行情和事后运行阻止候选即使人工判定通过(assessment):
    client, _, url, _, _, observation, command = assessment
    traces = observation["traces"]
    execution_id = next(
        key for key, trace in traces.items() if trace.start.isoformat() == "2026-11-04"
    )
    execution = traces[execution_id]
    traces[execution_id] = execution.model_copy(update={"market_policy": "synthetic_sse_main_v1"})
    blocked = client.put(url, json=command)
    assert blocked.status_code == 409 and "真实归档行情" in blocked.text
    traces[execution_id] = execution
    forward_id = next(
        key for key, trace in traces.items() if trace.start.isoformat() == "2026-11-27"
    )
    forward = traces[forward_id]
    traces[forward_id] = forward.model_copy(
        update={"strategy_run_finished_at": forward.first_session_open_at}
    )
    rejected = client.put(url, json=command)
    assert rejected.status_code == 409 and "信号时点" in rejected.text
    traces[forward_id] = forward
    assert client.put(url, json=command).status_code == 409
    observed = client.put(url, json={**command, "disposition": "observe"}).json()
    assert {row["outcome"] for row in observed["stages"]} == {"passed"}


def test_个股反转组合资格不会由单证券回测代替(assessment):
    client, _, url, _, _, _, command = assessment
    experiment = {
        **command,
        "family": "stock_reversal",
        "edge_hypothesis": {
            **command["edge_hypothesis"],
            "revenue_source": "idiosyncratic_reversal",
        },
    }
    rejected = client.put(url, json=experiment)
    assert rejected.status_code == 409 and "多头组合" in rejected.text
    observed = client.put(url, json={**experiment, "disposition": "observe"})
    assert observed.status_code == 200, observed.json()
    stages = {item["stage"]: item for item in observed.json()["stages"]}
    assert stages["execution_backtest"]["outcome"] == "unavailable"


def test_短线情绪成交资格须有分钟和队列归档(assessment):
    client, _, url, _, _, _, command = assessment
    experiment = {
        **command,
        "family": "sentiment_events",
        "edge_hypothesis": {
            **command["edge_hypothesis"],
            "revenue_source": "short_term_behavioral_premium",
        },
    }
    blocked = client.put(url, json=experiment)
    assert blocked.status_code == 409 and "排队" in blocked.text
    observed = client.put(url, json={**experiment, "disposition": "observe"})
    assert observed.status_code == 200, observed.json()
    stages = {item["stage"]: item for item in observed.json()["stages"]}
    assert stages["execution_backtest"]["outcome"] == "unavailable"


def test_研究路由只使用本人同口径证据且市场风险优先(assessment, monkeypatch, database):
    client, actor, url, _, _, observation, command = assessment
    route = VERSIONS + "/research-route"
    regime = MarketRegimeV5Read.model_construct(
        market="M2",
        labels=("M2",),
        transition="confirmed",
        version="test-v5",
    )
    snapshot = _snapshot().model_copy(update={"regime_v5": regime})
    monkeypatch.setattr(
        "app.api.v1.strategy_versions.read_market_environment", lambda: (snapshot, False)
    )
    assert client.get(route).json()["mode"] == "cash"
    invalid = {**command, "routing_scope": {"sub_strategy": "E2", "markets": ["M2"]}}
    assert client.put(url, json=invalid).status_code == 422
    scoped = {
        **command,
        "family": "leadership_momentum",
        "edge_hypothesis": {**command["edge_hypothesis"], "revenue_source": "trend_persistence"},
        "routing_scope": {"sub_strategy": "C2", "markets": ["M2", "M4", "M5"]},
    }
    rejected = client.put(url, json=scoped)
    assert rejected.status_code == 409 and "具备可估计残差" in rejected.json()["detail"]
    with Session(database) as db, db.begin():
        for check in command["checks"]:
            if check["stage"] in {"out_of_sample", "forward_validation"}:
                conclusion = db.get(ResearchConclusion, check["conclusion_id"])
                row = db.get(ResearchHypothesis, conclusion.hypothesis_id)
                row.leading_summary = {
                    "formed_on": "2026-11-10",
                    "shape": "C2",
                    "state": "research",
                    "evidence_id": conclusion.evidence_ids[0],
                    "candidate_count": 2,
                    "model_count": 12,
                }
    uncertified = client.put(url, json=scoped)
    assert uncertified.status_code == 409 and "预注册" in uncertified.text
    # 本用例以下核对认证通过后独立的健康、行情和风控门槛。
    monkeypatch.setattr(
        "app.application.strategy_evidence.StrategyEvidenceReviews.certification",
        lambda *_: StrategyCertificationRead(
            can_manage=True,
            level="L6",
            l6_ready=True,
            external_evidence_available=True,
            registration=None,
            finding=None,
            blockers=(),
        ),
    )
    saved = client.put(url, json=scoped)
    assert saved.status_code == 200, saved.json()
    assert client.get(route).json()["versions"][0]["reason"] == "missing_sample"

    distribution = ResearchReturnDistribution.model_validate(
        {
            "observations": 2,
            "mean_net_return": "0.02",
            "minimum_return": "-0.02",
            "maximum_return": "0.06",
            "positive_sessions": 1,
            "negative_sessions": 1,
            "flat_sessions": 0,
        }
    )
    traces = observation["traces"]
    for key, trace in traces.items():
        traces[key] = trace.model_copy(
            update={
                "asset_id": "600000.SH",
                "initial_cash": "10000",
                "distribution": distribution,
            }
        )
    forward_id = next(
        key for key, trace in traces.items() if trace.start.isoformat() == "2026-11-27"
    )
    original = traces[forward_id]
    traces[forward_id] = original.model_copy(update={"initial_cash": "9000"})
    assert client.get(route).json()["versions"][0]["reason"] == "different_inputs"
    traces[forward_id] = original.model_copy(
        update={
            "distribution": distribution.model_copy(
                update={"mean_net_return": distribution.minimum_return}
            )
        }
    )
    failed = client.get(route).json()
    assert failed["mode"] == "cash" and failed["versions"][0]["reason"] == "health_evidence_pending"
    assert failed["versions"][0]["forward_mean_lower"] is True
    traces[forward_id] = original
    result = client.get(route).json()
    assert result["mode"] == "cash"
    assert result["versions"][0]["reason"] == "health_evidence_pending"
    assert result["versions"][0]["gates"] == {
        "data": "passed",
        "certification": "passed",
        "market": "passed",
        "health": "pending",
        "risk": "pending",
    }
    assert result["versions"][0]["scope"]["sub_strategy"] == "C2"
    assert {definition["code"] for definition in result["definitions"]} == {
        "A1",
        "A2",
        "B1",
        "B2",
        "C1",
        "C2",
        "C3",
        "D1",
        "D2",
        "E1",
        "E2",
        "F1",
        "F2",
    }
    actor.id, actor.roles = "bob", [Role(code="viewer")]
    assert client.get(route).json()["versions"] == []
    actor.id, actor.roles = "alice", [Role(code="researcher")]
    etf = {
        **command,
        "expected_revision": 1,
        "routing_scope": {"sub_strategy": "B2", "markets": ["M2"]},
    }
    rejected = client.put(url, json=etf)
    assert rejected.status_code == 409
    assert "行业 ETF 研究方案" in rejected.json()["detail"]
    assert client.put(url, json={**etf, "disposition": "observe"}).status_code == 200
    assert client.get(route).json()["versions"][0]["reason"] == "evidence_pending"
    assert client.put(url, json={**scoped, "expected_revision": 2}).status_code == 200
    snapshot = snapshot.model_copy(update={"regime_v5": regime.model_copy(update={"market": "M4"})})
    assert client.get(route).json()["versions"][0]["reason"] == "matrix_observe"
    snapshot = snapshot.model_copy(update={"regime_v5": regime.model_copy(update={"market": "M5"})})
    assert client.get(route).json()["versions"][0]["reason"] == "matrix_pause"
    state = snapshot.state
    assert state is not None
    snapshot = snapshot.model_copy(update={"state": state.model_copy(update={"risk": "veto"})})
    stopped = client.get(route).json()
    assert stopped["mode"] == "cash" and stopped["market_blocker"] == "market_risk"
    assert stopped["market"] == "M6"
    row = next(row for row in stopped["matrix"] if row["market"] == "M6")
    assert set(row["permissions"].values()) == {"pause"}
    assert stopped["versions"][0]["reason"] == "market_risk"
    high_volatility = state.model_copy(
        update={"route": state.route.model_copy(update={"mode": "review"})}
    )
    snapshot = snapshot.model_copy(update={"state": high_volatility})
    assert client.get(route).json()["market_blocker"] == "market_risk"
    snapshot = snapshot.model_copy(update={"status": "loading", "state": state})
    assert client.get(route).json()["versions"][0]["reason"] == "market_data"
