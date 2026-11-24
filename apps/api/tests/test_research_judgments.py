"""证据类型、来源状态和假设期限及历史的应用与 HTTP 验收。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.research_projects import Projects, research_judgments
from app.application.research_judgments import ResearchJudgments
from app.models import AuditLog, ProgramRunRecord, Role
from tests.test_research_projects import MATERIAL, PATH, PROJECT, case, create  # noqa: F401

pytest_plugins = ["tests.test_program_run_execution"]


@pytest.fixture
def research(case, monkeypatch):  # noqa: F811
    client, actor, run_id, observation = case
    current = [datetime(2026, 11, 25, 2, tzinfo=UTC)]

    def controlled_clock(projects: Projects) -> ResearchJudgments:
        return ResearchJudgments(projects, lambda: current[0])

    monkeypatch.setitem(client.app.dependency_overrides, research_judgments, controlled_clock)
    return client, actor, run_id, observation, PATH + "/" + create(client)["id"], current


def post(client, path, key, payload):
    return client.post(path, headers={"Idempotency-Key": key}, json=payload)


def add_source(client, project, *, available=True, **overrides):
    response = client.post(project + "/references", json={**MATERIAL, **overrides})
    assert response.status_code == 200, response.json()
    source = response.json()
    if available:
        assert (
            client.put(
                f"{project}/references/{source['id']}/availability", json={"available": True}
            ).status_code
            == 200
        )
    return source


def evidence(source_id, **overrides):
    return {
        "reference_id": source_id,
        "title": "渠道订单变化",
        "statement": "登记订单环比变化及适用范围。",
        "direction": "support",
        "category": "fact",
        "effective_on": "2026-02-09",
        **overrides,
    }


def hypothesis(**overrides):
    return {
        "title": "需求恢复假设",
        "statement": "核心渠道到月底恢复。",
        "falsification": "连续两周订单低于已登记基准。",
        "expires_on": "2026-11-25",
        **overrides,
    }


def test_证据分类型和方向并回链已核对材料(database, research):
    client, _, _, _, project, _ = research
    source = add_source(client, project, available=False)
    path = project + "/evidence"
    data = evidence(source["id"])
    assert client.get(path).json() == {"items": [], "next_cursor": None}
    assert post(client, path, "fact", data).status_code == 409
    assert (
        client.put(
            f"{project}/references/{source['id']}/availability", json={"available": True}
        ).status_code
        == 200
    )
    fact = post(client, path, "fact", data).json()
    assert fact["category"] == "fact" and fact["direction"] == "support"
    assert fact["source"]["known_at"] == source["known_at"] and fact["effective_on"] == "2026-02-09"
    assert post(client, path, "fact", data).json() == fact
    assert post(client, path, "fact", {**data, "category": "opinion"}).status_code == 409
    assert post(client, path, "unknown", {**data, "category": "verdict"}).status_code == 422
    for kind in ("inference", "opinion"):
        assert (
            post(
                client, path, kind, evidence(source["id"], category=kind, direction="oppose")
            ).status_code
            == 200
        )
    assert {(e["direction"], e["category"]) for e in client.get(path).json()["items"]} == {
        ("support", "fact"),
        ("oppose", "inference"),
        ("oppose", "opinion"),
    }
    assert client.put(f"{project}/references/{source['id']}/withdrawal").status_code == 200
    historical = client.get(f"{path}/{fact['id']}").json()
    assert historical["statement"] == fact["statement"]
    assert historical["source"]["state"] == "withdrawn"
    assert post(client, path, "fact", data).json() == historical
    assert post(client, path, "later", data).status_code == 409
    with Session(database) as db:
        actions = db.scalars(select(AuditLog.action)).all()
        assert actions.count("research_evidence.added") == 3


def test_量化源授权失效保留证据摘要且恢复后可回读(database, research):
    client, _, run_id, observation, project, _ = research
    source = client.post(
        project + "/references", json={"kind": "quant", "title": "历史固定策略", "run_id": run_id}
    ).json()
    path = project + "/evidence"
    row = post(client, path, "quant", evidence(source["id"])).json()
    assert row["source"]["artifact_hash"] == observation["digest"]
    assert observation["calls"].count(True) == 1
    observation["allowed"] = False
    assert client.get(f"{path}/{row['id']}").json()["source"]["state"] == "unavailable"
    assert post(client, path, "new", evidence(source["id"])).status_code == 409
    observation["allowed"] = True
    assert client.get(f"{path}/{row['id']}").json() == row
    assert observation["calls"].count(True) == 1
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 1


def test_北京日末到期后取代并保留历史再证伪(database, research):
    client, _, _, _, project, now = research
    source = add_source(client, project)
    counter = post(
        client,
        project + "/evidence",
        "counter",
        evidence(source["id"], direction="oppose", category="inference"),
    ).json()["id"]
    path = project + "/hypotheses"
    assert client.get(path).json() == {"items": [], "next_cursor": None}
    assert post(client, path, "empty", hypothesis(falsification=" ")).status_code == 422
    assert post(client, path, "past", hypothesis(expires_on="2026-11-24")).status_code == 422
    first = post(client, path, "v1", hypothesis()).json()
    target = f"{path}/{first['id']}"
    assert first["status"] == "active" and first["version"] == 1
    assert first["expires_at"] == "2026-11-25T16:00:00Z"
    now[0] = datetime(2026, 11, 25, 16, tzinfo=UTC)
    expired = client.get(target).json()
    assert expired["status"] == "expired" and expired["expired_at"] == first["expires_at"]
    assert post(client, path, "v1", hypothesis()).json() == expired

    successor = hypothesis(
        statement="只验证高周转渠道。",
        expires_on="2026-12-01",
        basis_evidence_id=counter,
        reason="反证限制了适用范围。",
    )
    created = post(client, target + "/successor", "v2", successor)
    assert created.status_code == 200, created.json()
    second = created.json()
    assert second["version"] == 2 and second["predecessor_id"] == first["id"]
    assert post(client, target + "/successor", "v2", successor).json() == second
    assert post(client, target + "/successor", "parallel", successor).status_code == 409
    old = client.get(target).json()
    assert old["status"] == "superseded" and old["successor_id"] == second["id"]
    assert old["expired_at"] == first["expires_at"] and old["statement"] == first["statement"]
    assert old["disposal_evidence_id"] == counter and old["disposal_reason"] == successor["reason"]

    falsification = f"{path}/{second['id']}/falsification"
    payload = {"evidence_id": counter, "reason": "高周转渠道亦能观察到连续两周回落。"}
    falsified = client.put(falsification, json=payload).json()
    assert falsified["status"] == "falsified" and falsified["disposed_at"]
    assert client.put(falsification, json=payload).json() == falsified
    assert client.put(falsification, json={**payload, "reason": "覆盖原原因"}).status_code == 409
    now[0] = datetime(2026, 12, 2, 16, tzinfo=UTC)
    assert client.get(f"{path}/{second['id']}").json() == falsified
    assert {row["id"] for row in client.get(path).json()["items"]} == {first["id"], second["id"]}
    with Session(database) as db:
        actions = db.scalars(select(AuditLog.action)).all()
        assert actions.count("research_hypothesis.created") == 2
        assert actions.count("research_hypothesis.superseded") == 1
        assert actions.count("research_hypothesis.falsified") == 1


def test_禁止项目间串接引用或证据并限制只读和其他账号(research):
    client, actor, _, _, project, _ = research
    source = add_source(client, project)
    row = post(client, project + "/evidence", "own", evidence(source["id"])).json()
    other = PATH + "/" + post(client, PATH, "another", PROJECT).json()["id"]
    assert post(client, other + "/evidence", "cross", evidence(source["id"])).status_code == 404
    assert (
        post(
            client, other + "/hypotheses", "cross", hypothesis(basis_evidence_id=row["id"])
        ).status_code
        == 404
    )
    path = project + "/hypotheses"
    saved = post(client, path, "own", hypothesis(basis_evidence_id=row["id"])).json()
    assert client.get(f"{other}/hypotheses/{saved['id']}").status_code == 404
    assert client.get(f"{other}/evidence/{row['id']}").status_code == 404
    actor.roles = [Role(code="viewer")]
    assert client.get(f"{path}/{saved['id']}").json() == saved
    assert post(client, path, str(uuid4()), hypothesis()).status_code == 403
    assert (
        post(client, project + "/evidence", "read-only", evidence(source["id"])).status_code == 403
    )
    actor.id = "bob"
    assert client.get(path).status_code == 404
    assert client.get(f"{project}/evidence/{row['id']}").status_code == 404


def test_并发取代仅产生一个后继版本(research):
    client, _, _, _, project, _ = research
    source = add_source(client, project)
    row = post(client, project + "/evidence", "counter", evidence(source["id"])).json()
    path = project + "/hypotheses"
    original = post(client, path, "v1", hypothesis()).json()
    target = f"{path}/{original['id']}/successor"
    payload = hypothesis(expires_on="2026-12-05", basis_evidence_id=row["id"], reason="更新。")
    with ThreadPoolExecutor(max_workers=2) as workers:
        responses = list(workers.map(lambda key: post(client, target, key, payload), ("A", "B")))
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert len(client.get(path).json()["items"]) == 2
