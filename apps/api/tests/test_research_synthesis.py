"""验证研究结论版本、事件事实、人工复核和投资写入边界。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.research_projects import Projects, research_synthesis
from app.application.research_synthesis import ResearchSynthesis
from app.models import AuditLog, Order, Portfolio, Position, ProgramRunRecord, Role
from tests.test_research_judgments import add_source, evidence, hypothesis, post
from tests.test_research_projects import PATH, PROJECT, case, create  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]
APPROVE = {"decision": "approved", "reason": "已逐条审阅事实与来源。"}
REJECT = {"decision": "rejected", "reason": "冲突未解释清楚。"}


@pytest.fixture
def synthesis(case, monkeypatch):  # noqa: F811
    client, actor, run_id, observation = case
    current = [datetime(2026, 11, 24, tzinfo=UTC)]

    def clocked(projects: Projects) -> ResearchSynthesis:
        return ResearchSynthesis(projects, lambda: current[0])

    monkeypatch.setitem(client.app.dependency_overrides, research_synthesis, clocked)
    project = PATH + "/" + create(client)["id"]
    source = add_source(client, project)
    other = add_source(client, project, uri="zotero://select/library/items/COUNTER")
    positive = post(client, project + "/evidence", "support", evidence(source["id"])).json()
    negative = post(
        client,
        project + "/evidence",
        "oppose",
        evidence(
            other["id"],
            title="反方假设",
            direction="oppose",
            category="inference",
        ),
    ).json()
    saved = post(
        client, project + "/hypotheses", "hypothesis", hypothesis(expires_on="2099-01-01")
    ).json()
    draft = {
        "title": "条件式研究结论",
        "summary": "渠道改善需要持续复核。",
        "scope": "核心渠道。",
        "invalidation_condition": "连续两期低于基准。",
        "hypothesis_id": saved["id"],
        "evidence_ids": [positive["id"], negative["id"]],
    }
    event = {
        "title": "渠道订单变更",
        "event_type": "ORDER_DEMAND",
        "entities": ["合成公司", "核心渠道"],
        "published_on": "2026-02-09",
        "fact_ids": [positive["id"]],
        "assessment": "需要进一步确认是否存在季节性影响。",
    }
    return client, actor, project, draft, event, source, other, run_id, observation, current


def reviewed(client, path, command):
    response = client.put(path + "/review", json=command)
    assert response.status_code == 200, response.json()
    return response.json()


def test_结论需正反证据且获批后才取代旧版(database, synthesis):
    client, _, project, draft, _, _, _, _, _, _ = synthesis
    collection = project + "/conclusions"
    assert client.get(collection).json() == {"items": [], "next_cursor": None}
    assert (
        post(client, collection, "empty", {**draft, "invalidation_condition": ""}).status_code
        == 422
    )
    assert (
        post(
            client,
            collection,
            "same",
            {
                **draft,
                "evidence_ids": [draft["evidence_ids"][0]] * 2,
            },
        ).status_code
        == 422
    )
    first = post(client, collection, "v1", draft).json()
    assert first["status"] == "pending" and first["version"] == 1 and first["review"] is None
    assert (
        first["evidence"][1]["direction"] == "oppose"
        and first["evidence"][1]["source_state"] == "available"
    )
    assert post(client, collection, "v1", draft).json() == first
    assert post(client, collection, "v1", {**draft, "title": "冲突标题"}).status_code == 409
    root = collection + "/" + first["id"]
    successor = {**draft, "predecessor_id": first["id"]}
    assert post(client, collection, "early", successor).status_code == 409
    approved = reviewed(client, root, APPROVE)
    assert approved["review"]["reviewer_id"] == "alice"
    assert reviewed(client, root, APPROVE) == approved

    version2 = post(client, collection, "v2", successor).json()
    assert version2["status"] == "pending" and version2["version"] == 2
    assert client.get(root).json()["status"] == "approved"
    assert post(client, collection, "fork", successor).status_code == 409
    second_path = collection + "/" + version2["id"]
    assert reviewed(client, second_path, REJECT)["status"] == "rejected"
    assert client.get(root).json()["status"] == "approved"

    version3 = post(
        client,
        collection,
        "v3",
        {
            **draft,
            "predecessor_id": version2["id"],
            "summary": "修订范围后再次复核。",
        },
    ).json()
    third_path = collection + "/" + version3["id"]
    assert reviewed(client, third_path, APPROVE)["version"] == 3
    historical = client.get(root).json()
    assert historical["status"] == "superseded" and historical["review"] == approved["review"]
    assert (
        historical["successor_id"] == version2["id"]
        and historical["superseded_by_id"] == version3["id"]
    )
    marked = client.put(third_path + "/invalidation", json={"reason": "实际条件已经触发。"}).json()
    assert marked["status"] == "invalidated" and marked["review"]["decision"] == "approved"
    assert (
        client.put(third_path + "/invalidation", json={"reason": "实际条件已经触发。"}).json()
        == marked
    )
    assert (
        client.put(third_path + "/invalidation", json={"reason": "改写原失效理由。"}).status_code
        == 409
    )

    with Session(database) as db:
        actions = db.scalars(select(AuditLog.action)).all()
        assert actions.count("research_conclusion.approved") == 2
        assert actions.count("research_conclusion.superseded") == 1
        assert actions.count("research_conclusion.invalidated") == 1
        for model in (Portfolio, Position, Order):
            assert db.scalar(select(func.count()).select_from(model)) == 0
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1


def test_来源和假设失效阻止批准但保留证据回链(synthesis):
    client, _, project, draft, _, _, other, _, _, clock = synthesis
    collection = project + "/conclusions"
    saved = post(client, collection, "v1", draft).json()
    conclusion = collection + "/" + saved["id"]
    source = f"{project}/references/{other['id']}/availability"
    assert client.put(source, json={"available": False}).status_code == 200
    assert client.put(conclusion + "/review", json=APPROVE).status_code == 409
    result = client.get(conclusion).json()
    assert result["status"] == "pending"
    assert result["evidence"][1]["reference_id"] == other["id"]
    assert result["evidence"][1]["source_state"] == "unavailable"
    assert client.put(source, json={"available": True}).status_code == 200
    assert client.get(conclusion).json()["review_blockers"] == []
    clock[0] = datetime(2099, 1, 2, tzinfo=UTC)
    assert client.put(conclusion + "/review", json=APPROVE).status_code == 409
    assert reviewed(client, conclusion, REJECT)["status"] == "rejected"


def test_事件事实研判分离并要求人工复核(synthesis):
    client, _, project, draft, event, source, _, _, _, _ = synthesis
    collection = project + "/event-candidates"
    assert (
        post(
            client, collection, "inference", {**event, "fact_ids": draft["evidence_ids"]}
        ).status_code
        == 422
    )
    assert (
        post(client, collection, "future", {**event, "published_on": "2026-02-11"}).status_code
        == 422
    )
    assert post(client, collection, "auto", {**event, "approved": True}).status_code == 422
    saved = post(client, collection, "event", event).json()
    assert saved["status"] == "pending" and saved["assessment"] == event["assessment"]
    assert saved["available_at"] == saved["facts"][0]["known_at"]
    assert saved["facts"][0]["category"] == "fact" and saved["review"] is None
    endpoint = collection + "/" + saved["id"]
    permission = f"{project}/references/{source['id']}/availability"
    assert client.put(permission, json={"available": False}).status_code == 200
    assert client.put(endpoint + "/review", json=APPROVE).status_code == 409
    assert client.put(permission, json={"available": True}).status_code == 200
    approved = reviewed(client, endpoint, APPROVE)
    assert approved["review"]["decision"] == "approved"
    assert reviewed(client, endpoint, APPROVE) == approved
    assert client.put(endpoint + "/review", json=REJECT).status_code == 409


def test_结论和事件引用仅限本人项目且只读角色不能处置(synthesis):
    client, actor, project, draft, event, _, _, _, _, _ = synthesis
    conclusion = post(client, project + "/conclusions", "own", draft).json()["id"]
    candidate = post(client, project + "/event-candidates", "own", event).json()["id"]
    other = PATH + "/" + post(client, PATH, "other-project", PROJECT).json()["id"]
    assert post(client, other + "/conclusions", "cross-project", draft).status_code == 404
    assert post(client, other + "/event-candidates", "cross-project", event).status_code == 404
    assert client.get(other + "/conclusions/" + conclusion).status_code == 404
    endpoint = project + "/event-candidates/" + candidate
    actor.roles = [Role(code="viewer")]
    assert client.get(endpoint).status_code == 200
    assert client.put(endpoint + "/review", json=APPROVE).status_code == 403
    actor.id = "bob"
    assert client.get(endpoint).status_code == 404
    assert client.get(project + "/conclusions").status_code == 404


def test_并发人工处置只接受一个终态(synthesis):
    client, _, project, _, event, _, _, _, _, _ = synthesis
    collection = project + "/event-candidates"
    target = collection + "/" + post(client, collection, "same", event).json()["id"]
    with ThreadPoolExecutor(max_workers=2) as workers:
        outcomes = list(
            workers.map(lambda data: client.put(target + "/review", json=data), (APPROVE, REJECT))
        )
    assert sorted(result.status_code for result in outcomes) == [200, 409]


def test_量化源撤权只影响依据可用性不重跑(synthesis):
    client, _, project, draft, _, _, _, run_id, observation, _ = synthesis
    source = client.post(
        project + "/references",
        json={
            "kind": "quant",
            "title": "已保存策略结果",
            "run_id": run_id,
        },
    ).json()
    positive = post(client, project + "/evidence", "quant", evidence(source["id"])).json()
    result = post(
        client,
        project + "/conclusions",
        "quant-conclusion",
        {
            **draft,
            "evidence_ids": [positive["id"], draft["evidence_ids"][1]],
        },
    ).json()
    endpoint = project + "/conclusions/" + result["id"]
    observation["allowed"] = False
    assert client.get(endpoint).json()["evidence"][0]["source_state"] == "unavailable"
    assert client.put(endpoint + "/review", json=APPROVE).status_code == 409
    observation["allowed"] = True
    assert reviewed(client, endpoint, APPROVE)["status"] == "approved"
    assert observation["calls"].count(True) == 1
