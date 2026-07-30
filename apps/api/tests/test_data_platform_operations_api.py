from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from test_data_platform_run_creation import QUALITY_POLICY_ID, _seed_control_plane
from test_data_platform_source_selection_models import data_contract
from test_data_platform_workflow_execution import (
    _coordinator,
    _RecordingDelivery,
    _SuccessfulOperationHandler,
)
from test_migrations import run_alembic

from app.api.dependencies.data_platform import (
    get_data_platform_operations_service,
    get_data_platform_principal,
)
from app.application.data import (
    CatalogPrincipal,
    DataOperationsService,
    DataOutboxPublisher,
    DataPlatformUnitOfWorkFactory,
    DataTaskDispatcher,
    RunPartitionPlanner,
    RunPlanningTaskHandler,
    RunTaskGraphBuilder,
    TaskOperationRegistry,
)
from app.domain.data import (
    ControlAuditResourceType,
    DataTaskKind,
    OutboxEventStatus,
    RunStatus,
)
from app.infrastructure.data import (
    DATA_PLATFORM_SCHEMA,
    DataContractModel,
    DataPlatformBase,
    SqlAlchemyDataPlatformUnitOfWork,
    create_data_platform_session_factory,
)
from app.main import create_app

NOW = datetime(2026, 7, 30, 10, tzinfo=UTC)
ASSET_KEY = "cn_a_daily_bars"


def _context(
    tmp_path: Path,
) -> tuple[DataPlatformUnitOfWorkFactory, DataOperationsService]:
    engine = sa.create_engine(f"sqlite+pysqlite:///{tmp_path / 'operations-api.db'}")
    mapped = engine.execution_options(schema_translate_map={DATA_PLATFORM_SCHEMA: None})
    DataPlatformBase.metadata.create_all(mapped)
    session_factory = create_data_platform_session_factory(engine, test_mode=True)
    factory = cast(
        DataPlatformUnitOfWorkFactory,
        lambda: SqlAlchemyDataPlatformUnitOfWork(session_factory),
    )
    _seed_control_plane(factory)  # type: ignore[arg-type]
    contract = replace(
        data_contract(),
        default_quality_policy_version_id=QUALITY_POLICY_ID,
        definition_hash=None,
    )
    with factory() as unit_of_work:
        unit_of_work._active_session().execute(
            sa.update(DataContractModel)
            .where(DataContractModel.id == contract.id)
            .values(
                default_quality_policy_version_id=QUALITY_POLICY_ID,
                definition_hash=contract.definition_hash.value,
            )
        )
        unit_of_work.commit()
    return factory, DataOperationsService(factory, clock=lambda: NOW)


def _client(
    service: DataOperationsService,
) -> tuple[TestClient, dict[str, CatalogPrincipal]]:
    app = create_app()
    principal = {
        "value": CatalogPrincipal(
            subject="user:data-admin",
            roles=frozenset({"admin"}),
        )
    }
    app.dependency_overrides[get_data_platform_operations_service] = lambda: service
    app.dependency_overrides[get_data_platform_principal] = lambda: principal["value"]
    return TestClient(app), principal


def _manual_payload(*, reason: str = "补齐测试行情。") -> dict[str, object]:
    return {
        "selection_mode": "range",
        "run_target": "end_to_end",
        "scope": {
            "start": (NOW - timedelta(days=1)).isoformat(),
            "end": NOW.isoformat(),
            "partitions": [{"market": "CN", "trade_date": "2026-07-29"}],
            "entity_ids": [],
        },
        "release_channel": "production",
        "execution_budget": {"max_requests": 100},
        "reason": reason,
    }


def _automation_payload() -> dict[str, object]:
    return {
        "policy_key": "daily_bars_console",
        "asset_key": ASSET_KEY,
        "name": "日行情控制台自动化",
        "trigger_type": "interval",
        "trigger_config": {
            "interval_seconds": 3600,
            "anchor_at": (NOW + timedelta(hours=1)).isoformat(),
        },
        "selection_mode": "range",
        "run_target": "end_to_end",
        "scope_template": {
            "time_range": {
                "start": (NOW - timedelta(days=1)).isoformat(),
                "end": "scheduled_for",
            }
        },
        "release_channel": "production",
        "priority": 10,
        "overlap_policy": "queue",
        "catchup_mode": "latest",
        "max_catchup_runs": 1,
        "max_lookback_seconds": 86_400,
        "max_concurrent_runs": 1,
        "reason": "建立日行情自动化。",
    }


def test_manual_run_returns_202_is_idempotent_and_writes_actor_audit(
    tmp_path: Path,
) -> None:
    factory, service = _context(tmp_path)
    client, _ = _client(service)
    headers = {"Idempotency-Key": "manual:test:2026-07-29"}

    first = client.post(
        f"/api/v1/data/assets/{ASSET_KEY}/runs",
        json=_manual_payload(),
        headers=headers,
    )
    second = client.post(
        f"/api/v1/data/assets/{ASSET_KEY}/runs",
        json=_manual_payload(),
        headers=headers,
    )

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["reused"] is False
    assert second.json()["reused"] is True
    assert second.json()["run"]["id"] == first.json()["run"]["id"]
    run_id = first.json()["run"]["id"]
    with factory() as unit_of_work:
        audits = unit_of_work.control_audits.list_for_resource(
            ControlAuditResourceType.DATA_RUN.value,
            run_id,
            limit=20,
        )
    assert [(item.action.value, item.actor, item.reason) for item in audits] == [
        ("run_created", "user:data-admin", "补齐测试行情。")
    ]

    conflict = client.post(
        f"/api/v1/data/assets/{ASSET_KEY}/runs",
        json=_manual_payload(reason="相同幂等键的不同请求。"),
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "release_conflict"


def test_http_run_outbox_and_worker_close_the_same_durable_run(
    tmp_path: Path,
) -> None:
    factory, service = _context(tmp_path)
    client, _ = _client(service)
    response = client.post(
        f"/api/v1/data/assets/{ASSET_KEY}/runs",
        json=_manual_payload(),
        headers={"Idempotency-Key": "manual:dm64:http-worker"},
    )
    assert response.status_code == 202
    run_id = response.json()["run"]["id"]

    delivery = _RecordingDelivery()
    published = DataOutboxPublisher(
        factory,
        delivery,
        publisher_id="publisher:dm64:http-worker",
        clock=lambda: NOW,
    ).publish_available()
    graph_builder = RunTaskGraphBuilder(factory, clock=lambda: NOW)
    successful = _SuccessfulOperationHandler()
    handlers = {kind: successful for kind in DataTaskKind}
    handlers[DataTaskKind.PLAN_PARTITIONS] = RunPlanningTaskHandler(
        RunPartitionPlanner(factory, clock=lambda: NOW),
        graph_builder,
        clock=lambda: NOW,
    )
    executed = DataTaskDispatcher(
        _coordinator(factory),  # type: ignore[arg-type]
        TaskOperationRegistry(handlers),
        queue_name="data",
        worker_id="worker:dm64:http-worker",
        clock=lambda: NOW,
    ).drain(limit=100)

    detail = client.get(f"/api/v1/data/runs/{run_id}")
    assert detail.status_code == 200
    assert detail.json()["run"]["status"] == RunStatus.SUCCEEDED.value
    assert executed == len(detail.json()["tasks"])
    assert published.published == 1
    assert delivery.events[0].payload["run_id"] == run_id
    with factory() as unit_of_work:
        event = unit_of_work.outbox_events.get(delivery.events[0].id)
    assert event is not None
    assert event.status is OutboxEventStatus.PUBLISHED


def test_run_list_detail_cancel_retry_and_researcher_ownership(
    tmp_path: Path,
) -> None:
    factory, service = _context(tmp_path)
    client, principal = _client(service)
    created_ids: list[str] = []
    for index in range(3):
        response = client.post(
            f"/api/v1/data/assets/{ASSET_KEY}/runs",
            json=_manual_payload(reason=f"创建测试运行 {index}。"),
            headers={"Idempotency-Key": f"manual:page:{index}"},
        )
        assert response.status_code == 202
        created_ids.append(response.json()["run"]["id"])

    first_page = client.get("/api/v1/data/runs", params={"limit": 2})
    assert first_page.status_code == 200
    assert first_page.json()["total"] == 3
    assert len(first_page.json()["items"]) == 2
    cursor = first_page.json()["next_cursor"]
    second_page = client.get(
        "/api/v1/data/runs",
        params={"limit": 2, "cursor": cursor},
    )
    assert len(second_page.json()["items"]) == 1
    mismatched = client.get(
        "/api/v1/data/runs",
        params={"limit": 2, "cursor": cursor, "run_status": "queued"},
    )
    assert mismatched.status_code == 422
    assert mismatched.json()["detail"]["code"] == "invalid_request"

    run_id = created_ids[0]
    detail = client.get(f"/api/v1/data/runs/{run_id}")
    assert detail.status_code == 200
    assert len(detail.json()["tasks"]) == 1
    assert detail.json()["tasks"][0]["attempts"] == []
    assert "lease_token_hash" not in detail.text

    principal["value"] = CatalogPrincipal(
        subject="user:another-researcher",
        roles=frozenset({"researcher"}),
    )
    denied = client.post(
        f"/api/v1/data/runs/{run_id}/cancel",
        json={"reason": "不属于当前研究员。"},
    )
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "permission_denied"

    principal["value"] = CatalogPrincipal(
        subject="user:data-admin",
        roles=frozenset({"admin"}),
    )
    cancelled = client.post(
        f"/api/v1/data/runs/{run_id}/cancel",
        json={"reason": "停止测试运行。"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["run"]["status"] == "cancelled"
    assert cancelled.json()["run"]["error_code"] == "cancelled"
    assert "retry" in cancelled.json()["run"]["allowed_actions"]

    retried = client.post(
        f"/api/v1/data/runs/{run_id}/retry",
        json={"reason": "验证重跑链路。"},
        headers={"Idempotency-Key": "retry:test:1"},
    )
    assert retried.status_code == 202
    assert retried.json()["run"]["parent_run_id"] == run_id
    with factory() as unit_of_work:
        cancel_audits = unit_of_work.control_audits.list_for_resource(
            ControlAuditResourceType.DATA_RUN.value,
            run_id,
            limit=20,
        )
        retry_audits = unit_of_work.control_audits.list_for_resource(
            ControlAuditResourceType.DATA_RUN.value,
            retried.json()["run"]["id"],
            limit=20,
        )
    assert {item.action.value for item in cancel_audits} == {
        "run_created",
        "run_cancelled",
    }
    assert retry_audits[0].action.value == "run_retried"


def test_automation_lifecycle_immediate_trigger_and_schedule_cursor_isolation(
    tmp_path: Path,
) -> None:
    _factory, service = _context(tmp_path)
    client, principal = _client(service)

    created = client.post("/api/v1/data/automations", json=_automation_payload())
    assert created.status_code == 201
    assert created.json()["status"] == "draft"
    assert created.json()["lock_version"] == 1

    principal["value"] = CatalogPrincipal(
        subject="user:viewer",
        roles=frozenset({"viewer"}),
    )
    denied = client.patch(
        "/api/v1/data/automations/daily_bars_console",
        json={
            "expected_lock_version": 1,
            "status": "enabled",
            "reason": "Viewer 不可启用。",
        },
    )
    assert denied.status_code == 403

    principal["value"] = CatalogPrincipal(
        subject="user:data-admin",
        roles=frozenset({"admin"}),
    )
    enabled = client.patch(
        "/api/v1/data/automations/daily_bars_console",
        json={
            "expected_lock_version": 1,
            "status": "enabled",
            "reason": "通过验收后启用。",
        },
    )
    assert enabled.status_code == 200
    assert enabled.json()["status"] == "enabled"
    assert datetime.fromisoformat(
        enabled.json()["next_fire_at"].replace("Z", "+00:00")
    ) == NOW + timedelta(hours=1)
    before = enabled.json()

    triggered = client.post(
        "/api/v1/data/automations/daily_bars_console/runs",
        json={"reason": "立即验证数据链路。"},
        headers={"Idempotency-Key": "trigger:test:1"},
    )
    repeated = client.post(
        "/api/v1/data/automations/daily_bars_console/runs",
        json={"reason": "立即验证数据链路。"},
        headers={"Idempotency-Key": "trigger:test:1"},
    )
    assert triggered.status_code == 202
    assert triggered.json()["run"]["status"] == "queued"
    assert triggered.json()["firing"]["outcome"] == "run_created"
    assert repeated.status_code == 202
    assert repeated.json()["reused"] is True
    assert repeated.json()["run"]["id"] == triggered.json()["run"]["id"]
    trigger_conflict = client.post(
        "/api/v1/data/automations/daily_bars_console/runs",
        json={"reason": "同一幂等键的不同触发意图。"},
        headers={"Idempotency-Key": "trigger:test:1"},
    )
    assert trigger_conflict.status_code == 409
    assert trigger_conflict.json()["detail"]["code"] == "invalid_request"

    after = client.get("/api/v1/data/automations/daily_bars_console")
    assert after.status_code == 200
    assert after.json()["next_fire_at"] == before["next_fire_at"]
    assert after.json()["last_fire_at"] == before["last_fire_at"]
    assert {item["action"] for item in after.json()["recent_audits"]} == {
        "automation_triggered",
        "automation_status_changed",
        "automation_created",
    }


def test_operations_openapi_uses_target_dtos_and_run_error_codes() -> None:
    schema = create_app().openapi()
    expected = {
        "/api/v1/data/assets/{asset_key}/runs",
        "/api/v1/data/automations",
        "/api/v1/data/automations/{policy_key}",
        "/api/v1/data/automations/{policy_key}/runs",
        "/api/v1/data/runs",
        "/api/v1/data/runs/{run_id}",
        "/api/v1/data/runs/{run_id}/cancel",
        "/api/v1/data/runs/{run_id}/retry",
    }
    assert expected <= set(schema["paths"])
    components = schema["components"]["schemas"]
    for name in (
        "AcceptedDataRunRead",
        "AutomationPolicyRead",
        "DataRunDetailRead",
        "DataRunPageRead",
    ):
        assert name in components
    serialized = str({path: schema["paths"][path] for path in expected})
    assert "lease_token_hash" not in serialized


def test_control_audit_migration_is_append_only_on_sqlite(tmp_path: Path) -> None:
    database_path = tmp_path / "control-audit.sqlite"
    run_alembic(database_path, "upgrade", "head")

    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO control_audit_events (
                id, resource_type, resource_id, action, actor, reason, changes, occurred_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "d0000000-0000-0000-0000-000000000001",
                "data_run",
                "d0000000-0000-0000-0000-000000000002",
                "run_created",
                "user:test",
                "验证数据库不可变守卫。",
                "{}",
                NOW.isoformat(),
            ),
        )
        with pytest.raises(sqlite3.IntegrityError, match="不可变追加事实"):
            connection.execute(
                "UPDATE control_audit_events SET reason = ? WHERE id = ?",
                ("尝试改写。", "d0000000-0000-0000-0000-000000000001"),
            )
        with pytest.raises(sqlite3.IntegrityError, match="不可变追加事实"):
            connection.execute(
                "DELETE FROM control_audit_events WHERE id = ?",
                ("d0000000-0000-0000-0000-000000000001",),
            )
