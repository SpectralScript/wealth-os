"""验证冻结退出、真实模拟清仓及重新参与的独立事实链。"""

from datetime import datetime
from uuid import uuid4

import pytest

from app.api.v1.research_projects import Projects, protection_research
from app.application.protection_research import ProtectionResearch
from tests.test_holding_research import DAYS, holding, holding_sample, prepare, stamp  # noqa: F401
from tests.test_research_judgments import (  # noqa: F401
    add_source,
    evidence,
    hypothesis,
    post,
    research,
)
from tests.test_research_projects import case  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]


@pytest.fixture
def protection(holding, monkeypatch):  # noqa: F811
    client, actor, project, clock = holding

    def controlled(projects: Projects) -> ProtectionResearch:
        return ProtectionResearch(projects, lambda: clock[0])

    monkeypatch.setitem(client.app.dependency_overrides, protection_research, controlled)
    return client, actor, project, clock


def open_study(client, project, plan, cohort, packet):
    path = project + "/holding-studies"
    formed = post(client, path, uuid4().hex, plan)
    assert formed.status_code == 200, formed.json()
    path += "/" + formed.json()["id"]
    frozen = client.put(path + "/cohort", json=cohort)
    assert frozen.status_code == 200, frozen.json()
    result = client.put(path + "/result", json=packet)
    assert result.status_code == 200, result.json()
    return path, result.json()


def protection_sample(packet, risk_proof, price_source, *, hard=True):
    policy = {
        "horizon": 5,
        "atr_period": 2,
        "risk_limit_r": 1,
        "trend_sessions": 2,
        "trend_minimum": 2,
        "recovery_sessions": 2,
        "time_edge": "none",
        "edge_dimensions": ["relative", "feedback"],
        "trend_dimensions": ["structure", "midterm"],
        "trails": [{"activation_r": 0, "atr_multiple": 1}, {"activation_r": 2, "atr_multiple": 3}],
    }
    command = {
        "title": "初始风险与浮盈保护",
        "objective": "区分正常回调与结构性退潮。",
        "policy": policy,
    }
    bars = [
        {
            "symbol": "600000.SH",
            "day": DAYS[i],
            "known_at": stamp(DAYS[i]),
            "high": "102",
            "low": "98",
            "close": "100",
            "source_version": "ohlc",
        }
        for i in range(2)
    ]
    bars.extend(
        {
            "symbol": row["symbol"],
            "day": row["day"],
            "known_at": row["close_known_at"],
            "high": str(max(float(row["close"]), float(row["opening"])) + 4),
            "low": str(min(float(row["close"]), float(row["opening"])) - 2),
            "close": row["close"],
            "source_version": "ohlc",
        }
        for row in packet["daily"]
    )
    replay = {
        "as_of": packet["as_of"],
        "origin": "synthetic",
        "evidence_id": price_source,
        "bars": bars,
        "signals": [
            {
                "case_id": "case1",
                "day": DAYS[4],
                "known_at": stamp(DAYS[4]),
                "evidence_id": risk_proof,
                "dimensions": {"relative": "broken", "structure": "broken", "midterm": "weak"},
                "premises": "broken",
                "hard_risks": ["systemic"] if hard else [],
            }
        ],
    }
    return command, replay


def test_退出方案可以在持有观察阶段冻结并沿用最终回放(database, protection):
    client, _, project, clock = protection
    _, _, thesis, facts = prepare(client, project)
    plan, cohort, packet = holding_sample(thesis, *facts)
    plan["design"] = "prospective"
    packet["origin"] = "project_evidence"
    clock[0] = datetime.fromisoformat(stamp(DAYS[0], "15:10"))
    base = post(client, project + "/holding-studies", "early-holding", plan)
    holding_path = project + "/holding-studies/" + base.json()["id"]
    clock[0] = datetime.fromisoformat(stamp(DAYS[0], "20:00"))
    assert client.put(holding_path + "/cohort", json=cohort).status_code == 200
    clock[0] = datetime.fromisoformat(stamp(DAYS[2], "20:00"))
    observed = client.put(
        holding_path + "/observation",
        json={
            **packet,
            "as_of": stamp(DAYS[2], "19:00"),
            "daily": packet["daily"][:1],
            "feedback": packet["feedback"][:1],
        },
    )
    assert observed.status_code == 200, observed.json()
    definition, replay = protection_sample(packet, facts[1], facts[0])
    replay["origin"] = "project_evidence"
    exits = holding_path + "/exit-studies"
    frozen = post(client, exits, "early-protection", definition)
    assert frozen.status_code == 200, frozen.json()
    result_path = exits + "/" + frozen.json()["id"] + "/result"
    assert client.put(result_path, json=replay).status_code == 409
    clock[0] = datetime.fromisoformat(stamp(DAYS[8], "20:00"))
    assert client.put(holding_path + "/result", json=packet).status_code == 200
    result = client.put(result_path, json=replay)
    assert result.status_code == 200, result.json()
    outcome = result.json()["report"]["cases"][0]["outcomes"][0]["execution"]
    assert outcome["entry"] == observed.json()["report"]["cases"][0]["entry"]
    assert outcome["remaining"] == 0


def test_同笔成交退出实验及清仓后重新参与(database, protection):
    client, actor, project, clock = protection
    source, _, thesis, facts = prepare(client, project)
    plan, cohort, packet = holding_sample(thesis, *facts)
    original_path, original = open_study(client, project, plan, cohort, packet)
    assert float(original["report"]["cases"][0]["entry"]["fees"]) > 0
    source_protection = add_source(
        client, project, uri="zotero://open-pdf/library/items/PROTECT1?page=2"
    )
    risk = post(
        client, project + "/evidence", uuid4().hex, evidence(source_protection["id"])
    ).json()["id"]
    preview = client.post(
        project + "/protection-preview", json={"trail": {"activation_r": 2, "atr_multiple": 3}}
    )
    assert preview.status_code == 200, preview.json()
    assert preview.json()["profit"]["giveback"] == pytest.approx(0.4)
    assert preview.json()["profit"]["price_drawdown"] == pytest.approx(2 / 15)
    assert client.get(original_path + "/protection-preset").json()["policy"]["atr_period"] == 20
    path = original_path + "/exit-studies"
    definition, replay = protection_sample(packet, risk, facts[0])
    frozen = post(client, path, "first-exit", definition)
    assert frozen.status_code == 200, frozen.json()
    assert post(client, path, "first-exit", definition).json() == frozen.json()
    study = path + "/" + frozen.json()["id"]
    assert client.get(study + "/inputs").status_code == 404
    future = {**replay, "as_of": "2099-01-01T15:00:00+08:00"}
    assert client.put(study + "/result", json=future).status_code == 422
    evaluated = client.put(study + "/result", json=replay)
    assert evaluated.status_code == 200, evaluated.json()
    report = evaluated.json()["report"]
    assert report["candidate_count"] == 2 and report["entered"] == 1
    outcome = report["cases"][0]["outcomes"][0]
    assert {row["trigger"]["code"] for row in report["cases"][0]["outcomes"]} == {"X1"}
    assert outcome["trigger"]["day"] == DAYS[4] and outcome["execution"]["exit_at"].startswith(
        DAYS[5]
    )
    assert report["comparisons"][0]["portfolio"]["drawdown"] is not None
    assert client.get(study + "/inputs").json()["signals"][0]["evidence_id"] == risk
    assert client.put(study + "/result", json={**replay, "signals": []}).status_code == 409
    invalid = {
        "case_id": "case1",
        "arm": "survival",
        "new_study_id": original["id"],
        "new_case_id": "case1",
        "pattern": "breakout",
        "evidence_id": facts[1],
        "rationale": "登记新一轮突破条件。",
    }
    assert client.post(study + "/reentries", json=invalid).status_code == 422
    clock[0] = datetime.fromisoformat(stamp(DAYS[5], "10:00"))
    future_thesis = post(
        client,
        project + "/hypotheses",
        uuid4().hex,
        hypothesis(title="重新突破假设", expires_on="2030-01-01"),
    ).json()["id"]
    clock[0] = datetime.fromisoformat(stamp(DAYS[8], "20:00"))
    announcement = add_source(
        client,
        project,
        uri="zotero://open-pdf/library/items/NEWPROOF?page=1",
        known_at=stamp(DAYS[6], "15:10"),
    )
    fresh = post(client, project + "/evidence", uuid4().hex, evidence(announcement["id"])).json()[
        "id"
    ]
    added_plan, added_cohort, added_packet = holding_sample(future_thesis, facts[0], fresh)
    added_cohort["as_of"] = stamp(DAYS[5], "19:00")
    added_cohort["candidates"] = [
        {**added_cohort["candidates"][0], "discovered_at": stamp(DAYS[5])}
    ]
    added_packet["feedback"] = []
    added_packet["confirmations"] = [
        {
            **added_packet["confirmations"][0],
            "known_at": stamp(DAYS[6]),
            "observed_at": stamp(DAYS[6], "15:00"),
        }
    ]
    _, renewed = open_study(client, project, added_plan, added_cohort, added_packet)
    receipt = client.post(
        study + "/reentries", json={**invalid, "new_study_id": renewed["id"], "evidence_id": fresh}
    )
    assert receipt.status_code == 200, receipt.json()
    record = receipt.json()
    assert record["filled_at"].startswith(DAYS[7])
    assert float(record["price_difference_cost"]) == 1100
    assert float(record["total_entry_cost"]) == pytest.approx(1100 + float(record["fee"]))
    assert client.put(f"{project}/references/{source['id']}/withdrawal").status_code == 200
    assert client.get(study).json()["source_available"] is False
    actor.id = "bob"
    assert client.get(study).status_code == 404


def test_未清仓拒绝重新参与且保留份额(database, protection):
    client, _, project, _ = protection
    _, _, thesis, facts = prepare(client, project)
    plan, cohort, packet = holding_sample(thesis, *facts)
    packet["daily"][3]["opening"] = packet["daily"][3]["lower"]
    original_path, initial = open_study(client, project, plan, cohort, packet)
    definition, replay = protection_sample(packet, facts[1], facts[0])
    path = original_path + "/exit-studies"
    frozen = post(client, path, "blocked-exit", definition).json()
    study = path + "/" + frozen["id"]
    result = client.put(study + "/result", json=replay)
    assert result.status_code == 200, result.json()
    arm = result.json()["report"]["cases"][0]["outcomes"][0]
    assert arm["execution"]["remaining"] == 100 and arm["execution"]["net_return"] is None
    invalid = client.post(
        study + "/reentries",
        json={
            "case_id": "case1",
            "arm": "survival",
            "new_study_id": initial["id"],
            "new_case_id": "case1",
            "pattern": "pullback",
            "evidence_id": facts[1],
            "rationale": "可能修复，等待确认。",
        },
    )
    assert invalid.status_code == 422 and "清仓确认之前" in invalid.json()["detail"]
