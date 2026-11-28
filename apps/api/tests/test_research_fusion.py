"""覆盖证据分类、盲审与前向纸面研究的 HTTP 边界。"""

from datetime import datetime
from uuid import uuid4

import pytest

from app.api.v1.research_projects import Projects, research_fusion
from app.application.research_fusion import ResearchFusion
from tests.test_research_judgments import (  # noqa: F401
    add_source,
    evidence,
    hypothesis,
    post,
    research,
)
from tests.test_research_projects import case  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]
DAYS = ("2026-08-03", "2026-08-04", "2026-08-05", "2026-08-06")


@pytest.fixture
def fusion(research, monkeypatch):  # noqa: F811
    client, actor, _, _, project, clock = research

    def controlled(projects: Projects) -> ResearchFusion:
        return ResearchFusion(projects, lambda: clock[0])

    monkeypatch.setitem(client.app.dependency_overrides, research_fusion, controlled)
    return client, actor, project, clock


def stamp(day, clock="16:00"):
    return f"{day}T{clock}:00+08:00"


def fusion_plan(hypothesis_id, mode="blind", calendar=DAYS):
    return {
        "title": "独立主观审核增量",
        "hypothesis_id": hypothesis_id,
        "mode": mode,
        "strategy": "C1",
        "calendar": calendar,
        "horizon": 1,
        "universe": "同批历史可投机会",
        "quant_rule": "固定量化规则与数据时点",
        "human_protocol": "独立判断五项证据和关键反方",
        "execution_costs": "同起始资金、下一开盘尝试和同一税费",
    }


def fusion_case(code, outcome_index, evidence_ids, *, selected=True, blocked=False, calendar=DAYS):
    return {
        "case_id": code,
        "title": f"匿名观察 {code}",
        "formed_at": stamp(calendar[outcome_index]),
        "decision_until": stamp(calendar[outcome_index + 1], "09:00"),
        "quant_known_at": stamp(calendar[outcome_index]),
        "quant_selected": selected,
        "risk_veto": blocked,
        "risk_veto_reason": "当日集中流动性风险。" if blocked else None,
        "evidence_ids": evidence_ids,
    }


def fusion_judgment(decision="include", status="supported"):
    return {
        "decision": decision,
        "audit": {
            name: {"status": status, "rationale": "留存当时证据的独立判断依据。"}
            for name in ("source", "authenticity", "timeliness", "materiality", "pricing")
        },
        "counterargument": "价格或已充分反映消息。",
        "open_question": "后续合同兑现的持续性。",
        "minutes": 12,
    }


def prepare(client, project):
    source = add_source(client, project, uri="zotero://open-pdf/library/items/FUSION1?page=12")
    extra = add_source(client, project, uri="zotero://open-pdf/library/items/FUSION2?page=3")
    fact = post(client, project + "/evidence", uuid4().hex, evidence(source["id"])).json()
    second = post(client, project + "/evidence", uuid4().hex, evidence(extra["id"])).json()
    question = post(
        client, project + "/evidence", uuid4().hex, evidence(extra["id"], category="question")
    )
    assert question.status_code == 200 and question.json()["category"] == "question"
    hypothesis_response = post(
        client, project + "/hypotheses", uuid4().hex, hypothesis(expires_on="2030-01-01")
    )
    assert hypothesis_response.status_code == 200, hypothesis_response.json()
    return (
        source,
        hypothesis_response.json()["id"],
        [fact["id"], second["id"], question.json()["id"]],
    )


def fusion_packet(evidence_id):
    return {
        "evidence_id": evidence_id,
        "origin": "synthetic",
        "as_of": stamp(DAYS[-1], "18:00"),
        "outcomes": [
            {
                "case_id": key,
                "known_at": stamp(DAYS[after]),
                "if_selected_net_return": net,
                "attempted_arms": arms,
            }
            for key, after, net, arms in (
                ("L01", 1, 0.03, ["q"]),
                ("L02", 2, -0.02, ["q", "h", "qh"]),
                ("L03", 3, 0.015, ["h"]),
                ("L04", 3, -0.15, []),
            )
        ],
        "ledger": [
            {"day": day, "known_at": stamp(day), "q": q, "qh": qh, "h": h}
            for day, (q, qh, h) in zip(
                DAYS,
                [(0, 0, 0), (0.03, 0, 0), (-0.02, -0.02, -0.02), (0, 0, 0.015)],
                strict=True,
            )
        ],
    }


def test_盲审遮蔽收益并冻结三组同口径复算(database, fusion):
    client, actor, project, _ = fusion
    source, thesis, facts = prepare(client, project)
    plan = fusion_plan(thesis)
    path = project + "/fusion-studies"
    # 问题可进入审查，但不能单独决定假设真伪。
    assert (
        client.put(
            f"{project}/hypotheses/{thesis}/falsification",
            json={"evidence_id": facts[2], "reason": "尚待核实"},
        ).status_code
        == 422
    )
    created = post(client, path, "blind", plan)
    assert created.status_code == 200, created.json()
    assert post(client, path, "blind", plan).json() == created.json()
    assert post(client, path, "blind", {**plan, "title": "另一个实验"}).status_code == 409
    detail = path + "/" + created.json()["id"]
    packet = fusion_packet(facts[0])
    assert client.put(detail + "/result", json=packet).status_code == 409
    candidates = [
        fusion_case("L01", 0, facts),
        fusion_case("L02", 1, facts),
        fusion_case("L03", 2, facts, selected=False),
        fusion_case("L04", 2, facts, blocked=True),
    ]
    late_q = {**candidates[0], "quant_known_at": stamp(DAYS[1])}
    assert (
        client.post(detail + "/cases", json={"source_id": facts[0], "cases": [late_q]}).status_code
        == 422
    )
    batch = {"source_id": facts[0], "cases": candidates}
    registered = client.post(detail + "/cases", json=batch)
    assert registered.status_code == 200, registered.json()
    blind = registered.json()
    assert blind["quant_rule"] is None and blind["calendar"] == [] and blind["report"] is None
    for row in blind["cases"]:
        assert (
            row["quant_selected"] is None and row["formed_at"] is None and row["risk_veto"] is None
        )
        assert all(item["id"] is None and item["known_at"] is None for item in row["evidence"])
    assert client.post(detail + "/cases", json=batch).json() == blind
    assert (
        client.post(
            detail + "/cases",
            json={"source_id": facts[0], "cases": [fusion_case("extra", 0, facts)]},
        ).status_code
        == 409
    )
    assert client.put(detail + "/seal").status_code == 409
    for key, decision in [
        ("L01", "exclude"),
        ("L02", "include"),
        ("L03", "include"),
        ("L04", "include"),
    ]:
        reply = client.put(f"{detail}/cases/{key}/judgment", json=fusion_judgment(decision))
        assert reply.status_code == 200, reply.json()
    assert (
        client.put(f"{detail}/cases/L01/judgment", json=fusion_judgment("include")).status_code
        == 409
    )
    sealed = client.put(detail + "/seal").json()
    assert sealed["quant_rule"] == plan["quant_rule"] and sealed["cases"][0]["quant_selected"]
    assert sealed["cases"][0]["evidence"][0]["id"] == facts[0]
    early = {**packet["outcomes"][0], "known_at": stamp(DAYS[0])}
    assert client.put(detail + "/result", json={**packet, "outcomes": [early]}).status_code == 422
    done = client.put(detail + "/result", json=packet)
    assert done.status_code == 200, done.json()
    result = done.json()
    report = result["report"]
    assert [row["selected"] for row in report["arms"]] == [2, 1, 2]
    assert report["hybrid_positive_missed"] == report["risk_vetoes"] == 1
    assert report["incremental_net_return"] == pytest.approx(-0.0294)
    assert report["arms"][1]["research_minutes"] == 48
    assert report["arms"][0]["discipline_rate"] == 1.0
    assert client.put(detail + "/result", json=packet).json() == result
    assert client.put(detail + "/result", json={**packet, "outcomes": []}).status_code == 409
    assert client.get(detail + "/inputs").json()["outcomes"][1]["case_id"] == "L02"
    assert client.put(f"{project}/references/{source['id']}/withdrawal").status_code == 200
    assert client.get(detail).json()["sources_available"] is False
    actor.id = "bob"
    assert client.get(detail).status_code == client.get(detail + "/inputs").status_code == 404


def test_前向窗口拒绝事后补写并保留未审查记录(database, fusion):
    client, _, project, now = fusion
    _, thesis, facts = prepare(client, project)
    days = ("2026-12-01", "2026-12-02", "2026-12-03")
    path = project + "/fusion-studies"
    payload = fusion_plan(thesis, "forward", days)
    assert post(client, path, "historical", {**payload, "calendar": DAYS}).status_code == 422
    created = post(client, path, "paper", payload)
    assert created.status_code == 200, created.json()
    detail = path + "/" + created.json()["id"]
    same_document = add_source(client, project, uri="zotero://select/library/items/FUSION1")
    duplicate_fact = post(
        client, project + "/evidence", uuid4().hex, evidence(same_document["id"])
    ).json()["id"]
    batch = {
        "source_id": facts[0],
        "cases": [fusion_case("P01", 0, [facts[0], duplicate_fact, facts[2]], calendar=days)],
    }
    assert client.post(detail + "/cases", json=batch).status_code == 422
    now[0] = datetime.fromisoformat(stamp(days[0], "17:00"))
    registered = client.post(detail + "/cases", json=batch)
    assert registered.status_code == 200, registered.json()
    no_corroboration = client.put(f"{detail}/cases/P01/judgment", json=fusion_judgment())
    assert no_corroboration.status_code == 422
    assert client.put(detail + "/seal").status_code == 409
    now[0] = datetime.fromisoformat(stamp(days[1], "09:00"))
    assert (
        client.put(
            f"{detail}/cases/P01/judgment", json=fusion_judgment("defer", "uncertain")
        ).status_code
        == 409
    )
    assert client.get(detail).json()["cases"][0]["state"] == "late"
    now[0] = datetime.fromisoformat(stamp(days[-1], "17:00"))
    sealed = client.put(detail + "/seal")
    assert sealed.status_code == 200, sealed.json()
    assert sealed.json()["cases"][0]["state"] == "missing"
    data = {
        "evidence_id": facts[0],
        "origin": "synthetic",
        "as_of": stamp(days[-1]),
        "outcomes": [],
        "ledger": [],
    }
    evaluated = client.put(detail + "/result", json=data)
    assert evaluated.status_code == 200, evaluated.json()
    report = evaluated.json()["report"]
    assert report["judgments"] == 0 and report["hybrid_missing_judgment"] == 1
    assert report["hybrid_filtered"] == 0
    assert all(row["net_return"] is None for row in report["arms"])
