import re
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app


@contextmanager
def build_api_client() -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    ).execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    def override_get_db() -> Generator[Session, None, None]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)


def register(client: TestClient, email: str = "workflow@example.com") -> dict[str, object]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePass123!",
            "display_name": "工作流用户",
        },
    )
    assert response.status_code == 201
    return response.json()


def headers(tokens: dict[str, object]) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def create_payload() -> dict[str, object]:
    return {
        "workflow_id": "WA-WF-11",
        "object_type": "Change",
        "object_title": "将 WealthQuant 升级为 WealthOS",
        "object_status": "DRAFT",
        "execution_mode": "HUMAN_IN_LOOP",
        "trigger_reason": "最新 WealthAtlas 已定义 WealthOS 数字运行平台。",
        "expected_outcome": "建立可运行、可审计的 WorkflowRun 核心闭环。",
        "allowed_scope": "当前 wealth-os 仓库内的代码、迁移、测试与文档。",
        "completion_criteria": "代码、迁移、API、Web 与测试均可复核。",
        "as_of": datetime(2026, 8, 9, 12, 0, tzinfo=UTC).isoformat(),
        "source_ids": ["WA-ARCH-20260809-04", "WA-OPS-20260809-11"],
        "input_versions": {"atlas_arch": "WA-ARCH-20260809-04"},
        "unknowns": [],
        "result_location": "Git / wealth-os",
        "next_action": "核对当前代码和正式规则。",
    }


def test_workflow_catalog_exposes_all_formal_workflows() -> None:
    with build_api_client() as client:
        tokens = register(client)
        response = client.get("/api/v1/workflows/catalog", headers=headers(tokens))

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 11
    assert payload[0]["workflow_id"] == "WA-WF-01"
    assert payload[-1]["workflow_id"] == "WA-WF-11"
    assert payload[-1]["steps"][0]["title"] == "定义系统问题"
    assert payload[-1]["steps"][-1]["title"] == "验收与关闭"


def test_create_and_read_workflow_run_with_tasks_and_audit() -> None:
    with build_api_client() as client:
        tokens = register(client)
        response = client.post(
            "/api/v1/workflows/runs",
            headers=headers(tokens),
            json=create_payload(),
        )
        assert response.status_code == 201
        created = response.json()
        detail = client.get(
            f"/api/v1/workflows/runs/{created['id']}",
            headers=headers(tokens),
        )

    assert detail.status_code == 200
    payload = detail.json()
    assert re.fullmatch(r"WR-\d{8}-[0-9A-F]{8}", payload["run_number"])
    assert payload["workflow_name"] == "系统建设与改进"
    assert payload["status"] == "OPEN"
    assert len(payload["tasks"]) == 8
    assert payload["tasks"][5]["execution_mode"] == "AUTOMATED"
    assert payload["audit_events"][0]["action"] == "workflow_run.created"


def test_waiting_human_requires_one_question_and_records_decision() -> None:
    with build_api_client() as client:
        tokens = register(client)
        created = client.post(
            "/api/v1/workflows/runs",
            headers=headers(tokens),
            json=create_payload(),
        ).json()
        invalid = client.patch(
            f"/api/v1/workflows/runs/{created['id']}/status",
            headers=headers(tokens),
            json={
                "status": "WAITING_HUMAN",
                "reason": "需要确认范围。",
                "next_action": "等待人工确认。",
            },
        )
        waiting = client.patch(
            f"/api/v1/workflows/runs/{created['id']}/status",
            headers=headers(tokens),
            json={
                "status": "WAITING_HUMAN",
                "reason": "需要确认范围。",
                "next_action": "等待人工确认。",
                "human_question": "是否批准当前仓库内的首期实现范围？",
            },
        )
        approval = waiting.json()["approvals"][0]
        decided = client.post(
            f"/api/v1/workflows/runs/{created['id']}/approvals/{approval['id']}/decision",
            headers=headers(tokens),
            json={
                "decision": "APPROVED",
                "decision_note": "批准首期范围。",
                "conditions": ["保留人工决定边界"],
                "next_action": "开始实施。",
            },
        )
        detail = client.get(
            f"/api/v1/workflows/runs/{created['id']}",
            headers=headers(tokens),
        )

    assert invalid.status_code == 409
    assert waiting.status_code == 200
    assert decided.status_code == 200
    assert decided.json()["decision"] == "APPROVED"
    assert detail.json()["status"] == "IN_REVIEW"
    assert detail.json()["next_action"] == "开始实施。"


def test_completion_requires_verified_read_back() -> None:
    with build_api_client() as client:
        tokens = register(client)
        created = client.post(
            "/api/v1/workflows/runs",
            headers=headers(tokens),
            json=create_payload(),
        ).json()
        client.patch(
            f"/api/v1/workflows/runs/{created['id']}/status",
            headers=headers(tokens),
            json={
                "status": "IN_REVIEW",
                "reason": "开始实施。",
                "next_action": "执行测试。",
            },
        )
        invalid = client.patch(
            f"/api/v1/workflows/runs/{created['id']}/status",
            headers=headers(tokens),
            json={
                "status": "COMPLETED",
                "reason": "实现完成。",
                "next_action": "人工验收。",
            },
        )
        assert invalid.status_code == 409
        assert invalid.json()["detail"] == "完成前必须完成全部 WorkflowTask。"
        for task in created["tasks"]:
            task_update = client.patch(
                f"/api/v1/workflows/runs/{created['id']}/tasks/{task['id']}",
                headers=headers(tokens),
                json={
                    "status": "COMPLETED",
                    "actual_actor": "WealthOS 验收",
                    "completion_evidence": f"已核验步骤：{task['title']}",
                    "output_refs": ["test://workflow-completion"],
                    "next_action": "继续完成剩余步骤。",
                },
            )
            assert task_update.status_code == 200
        completed = client.patch(
            f"/api/v1/workflows/runs/{created['id']}/status",
            headers=headers(tokens),
            json={
                "status": "COMPLETED",
                "reason": "实现与测试完成。",
                "next_action": "人工验收后安排下一切片。",
                "result_object_id": "commit:pending",
                "result_object_version": "WA-ARCH-20260809-04",
                "result_object_status": "VALIDATED",
                "result_write_status": "VERIFIED",
                "completion_evidence": "API 定向测试通过并完成结果回读。",
            },
        )

    assert completed.status_code == 200
    assert completed.json()["status"] == "COMPLETED"
    assert completed.json()["result_read_at"] is not None
