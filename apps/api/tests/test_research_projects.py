"""研究项目的事务幂等、授权和来源状态验收。"""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.api.v1.research_projects import router
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.db.session import get_db
from app.domain.research_projects import ResearchResultIdentity, material_uri
from app.models import AuditLog, ProgramRunRecord, Role, User

pytest_plugins = ["tests.test_program_run_execution"]
PATH = "/api/v1/research-projects"
PROJECT = {
    "title": "盈利韧性研究",
    "focus": "600000.SH",
    "question": "需求回落期间的成本改善能否持续？",
}
MATERIAL = {
    "kind": "zotero",
    "title": "样本材料",
    "uri": "zotero://open-pdf/library/items/SYNTHA001?page=12",
    "known_at": "2026-02-10T08:00:00+08:00",
}


@pytest.fixture
def case(database, monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    actor = User(id="alice", is_active=True, roles=[Role(code="researcher")])
    app.dependency_overrides[get_current_user] = lambda: actor

    def session():
        with Session(database) as db:
            yield db

    app.dependency_overrides[get_db] = session
    run_id = str(uuid4())
    with Session(database) as db, db.begin():
        db.add(
            ProgramRunRecord(
                id=run_id,
                owner_user_id="alice",
                idempotency_key="fixture",
                request_hash="1" * 64,
                fingerprint="2" * 64,
                status="SUCCEEDED",
                lock_version=1,
                input_json="{}",
                environment_json="{}",
                snapshot={},
                created_at=datetime.now(UTC),
            )
        )
    observation = {"allowed": True, "digest": "sha256:" + "a" * 64, "calls": []}

    def inspect(db, owner, identifier, verify):
        if identifier != run_id or owner != "alice":
            raise ExecutionNotFoundError("未找到该运行。")
        if not observation["allowed"]:
            raise ExecutionForbiddenError("固定输入已失去授权。")
        observation["calls"].append(verify)
        return ResearchResultIdentity(
            operation="strategy.run",
            artifact_hash=observation["digest"],
            known_at=datetime(2026, 11, 12, 11, tzinfo=UTC),
        )

    monkeypatch.setattr("app.api.v1.research_projects.inspect_result", inspect)
    with TestClient(app) as client:
        yield client, actor, run_id, observation


def create(client):
    response = client.post(PATH, headers={"Idempotency-Key": "sample"}, json=PROJECT)
    assert response.status_code == 200, response.json()
    return response.json()


def test_私有项目创建可重试且只读账号不能写入(database, case):
    client, actor, _, _ = case
    assert client.get(PATH).json() == {"items": [], "next_cursor": None}
    project = create(client)
    assert create(client) == project
    collision = client.post(
        PATH,
        headers={"Idempotency-Key": "sample"},
        json={**PROJECT, "focus": "其他证券"},
    )
    assert collision.status_code == 409
    assert client.get(PATH).json()["items"] == [project]
    actor.roles = [Role(code="viewer")]
    assert client.get(f"{PATH}/{project['id']}").json()["can_manage"] is False
    assert client.post(PATH, headers={"Idempotency-Key": "new"}, json=PROJECT).status_code == 403
    actor.id = "bob"
    assert client.get(f"{PATH}/{project['id']}").status_code == 404
    assert client.get(f"{PATH}/{project['id']}/references").status_code == 404
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(AuditLog)) == 1


@pytest.mark.parametrize(
    "link",
    [
        "javascript:alert(1)",
        "file:///Users/example/private",
        "https://example.invalid/fulltext",
        "obsidian://open?vault=Sample&file=../private",
        "obsidian://open?vault=Sample&path=%2Fprivate",
        "obsidian://open?vault=%2FUsers%2Fname&file=research.md",
        "zotero://open-pdf/library/items/SYNTHA001?page=0",
    ],
)
def test_拒绝正文地址和越过定位器边界的链接(link):
    with pytest.raises(ValueError, match="定位"):
        material_uri(link)


def test_材料仅登记定位可得时间以及人工可用与撤回(database, case):
    client, _, _, _ = case
    project = create(client)
    path = f"{PATH}/{project['id']}/references"
    assert client.post(path, json={**MATERIAL, "body": "不保存全文"}).status_code == 422
    assert client.post(path, json={**MATERIAL, "kind": "obsidian"}).status_code == 422
    failed = client.post(path, json={**MATERIAL, "known_at": "2999-01-01T00:00:00Z"})
    assert failed.status_code == 422
    row = client.post(path, json=MATERIAL).json()
    assert row["state"] == "unverified" and row["known_at"].startswith("2026-02-10T00:00")
    assert row["uri"] == MATERIAL["uri"]
    assert client.post(path, json=MATERIAL).json() == row
    note = client.post(
        path,
        json={
            **MATERIAL,
            "kind": "obsidian",
            "uri": "obsidian://open?vault=Sample%20Vault&file=研究/材料",
        },
    ).json()
    assert (
        note["uri"]
        == "obsidian://open?vault=Sample%20Vault&file=%E7%A0%94%E7%A9%B6%2F%E6%9D%90%E6%96%99"
    )
    target = f"{path}/{row['id']}"
    unavailable = client.put(target + "/availability", json={"available": False}).json()
    assert unavailable["state"] == "unavailable"
    assert client.put(target + "/availability", json={"available": False}).json() == unavailable
    assert (
        client.put(target + "/availability", json={"available": True}).json()["state"]
        == "available"
    )
    withdrawn = client.put(target + "/withdrawal").json()
    assert withdrawn["state"] == "withdrawn"
    assert client.put(target + "/withdrawal").json() == withdrawn
    assert client.put(target + "/availability", json={"available": True}).status_code == 409
    with Session(database) as db:
        actions = db.scalars(select(AuditLog.action)).all()
        assert actions.count("research_reference.state_changed") == 3
        assert actions.count("research_reference.added") == 2


def test_固定量化引用核验原结果并识别授权及摘要漂移(case):
    client, actor, run_id, observation = case
    project = create(client)
    path = f"{PATH}/{project['id']}/references"
    payload = {"kind": "quant", "title": "固定结果", "run_id": run_id}
    assert client.post(path, json={**payload, "run_id": str(uuid4())}).status_code == 404
    row = client.post(path, json=payload).json()
    assert row["run_id"] == run_id and row["artifact_hash"] == observation["digest"]
    assert observation["calls"].count(True) == 1
    assert client.post(path, json=payload).json() == row
    assert observation["calls"].count(True) == 1
    observation["allowed"] = False
    (stale,) = client.get(path).json()["items"]
    assert stale["state"] == "unavailable" and stale["artifact_hash"] == row["artifact_hash"]
    actor.id = "bob"
    assert client.get(path).status_code == 404
    actor.id = "alice"
    observation.update(allowed=True, digest="sha256:" + "b" * 64)
    assert client.get(path).json()["items"][0]["state"] == "unavailable"
    assert (
        client.put(f"{path}/{row['id']}/availability", json={"available": True}).status_code == 409
    )
    assert client.put(f"{path}/{row['id']}/withdrawal").json()["state"] == "withdrawn"


def test_引用分页只返回本项目记录(case):
    client, _, _, _ = case
    project = create(client)
    path = f"{PATH}/{project['id']}/references"
    for index in range(21):
        assert (
            client.post(
                path,
                json={
                    **MATERIAL,
                    "uri": f"zotero://select/library/items/ITEM{index}",
                },
            ).status_code
            == 200
        )
    first = client.get(path).json()
    assert len(first["items"]) == 20
    second = client.get(path, params={"cursor": first["next_cursor"]}).json()
    assert len(second["items"]) == 1 and second["next_cursor"] is None
    assert second["items"][0]["id"] > first["items"][-1]["id"]
