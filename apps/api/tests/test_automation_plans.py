"""运行计划只预检研究计算，使用固定日历与已授权的输入。"""

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.automation_plans import automation_plans, router
from app.application.automation_plans import AutomationPlans
from app.application.program_runs import ExecutionNotFoundError
from app.application.source_control_contracts import CatalogPrincipal
from app.domain.execution_identity import canonical
from app.domain.strategy_applications import StrategyPreflight
from app.models import AuditLog, ProgramRunRecord, StrategyExecutionApplication, StrategyVersion

pytest_plugins = ["tests.test_program_run_execution"]

PATH = "/automation-plans"
HASH = "sha256:" + "d" * 64
EVIDENCE = Path(__file__).resolve().parents[3] / "docs/project/evidence/os-p05-s05"


@pytest.fixture
def fixture_app(database, monkeypatch):
    saved = json.loads((EVIDENCE / "strategy-application.json").read_text())
    template = StrategyPreflight.model_validate(
        {key: saved[key] for key in ("plan", "snapshot", "snapshot_hash")}
    )
    v = template.snapshot.receipt
    now = datetime(2026, 9, 21, tzinfo=UTC)
    with Session(database) as db, db.begin():
        db.add(
            StrategyVersion(
                id=str(template.plan.strategy_version_id),
                owner_user_id="alice",
                name=v.package.name,
                version=v.package.version,
                artifact_id=v.artifact_id,
                receipt=v.model_dump(mode="json"),
                enabled=True,
                revision=1,
                created_at=now,
            )
        )
        db.flush()
        db.add(
            StrategyExecutionApplication(
                id=saved["id"],
                owner_user_id="alice",
                strategy_version_id=str(template.plan.strategy_version_id),
                snapshot_hash=template.snapshot_hash,
                plan_json=canonical(template.plan.model_dump(mode="json")),
                snapshot_json=canonical(template.snapshot.model_dump(mode="json")),
                created_at=now,
            )
        )

    knobs = SimpleNamespace(owner="alice", editor=True, drift=False, input_ready=True, seen=[])
    ref = str(uuid4())
    body = {
        "name": "收盘复核",
        "application_id": saved["id"],
        "calendar_reference_id": ref,
        "calendar_version_id": HASH,
        "calendar_id": "sse_a_share",
        "frequency": "trading_daily",
        "scheduled_time": "16:00",
        "deadline": "17:00",
        "profile_id": HASH,
        "budget": {"wall_seconds": 60, "memory_mb": 256},
    }

    def load(identifier):
        if identifier != saved["id"] or knobs.owner != "alice":
            raise ExecutionNotFoundError("未找到该策略执行申请。")
        return saved

    class Browser:
        def describe(self, principal, reference_id):
            assert principal.subject == "user:alice"
            if reference_id != ref:
                from app.application.source_control_contracts import CatalogNotFoundError

                raise CatalogNotFoundError("无日历授权。")
            return {
                "reference": {"item_code": "cn_a_trade_calendar"},
                "version_id": HASH,
                "data_name": "trading_calendar",
                "kind": "standard",
            }

        def preview(self, principal, reference_id, request, limit):
            assert request.version_id == HASH and request.symbols == ("sse_a_share",)
            assert request.range_field == "calendar_date" and limit == 2
            day = request.range_start.day
            knobs.seen.append(day)
            if day == 24:
                return {"query_hash": HASH, "total_rows": 0, "rows": []}
            row = {
                "known_at": "2026-09-22T09:00:00Z" if day == 22 else "2026-09-21T00:00:00Z",
                "is_open": day != 26,
                "previous_trading_date": "2026-09-23" if day == 25 else "2026-09-08",
            }
            return {"query_hash": HASH, "total_rows": 1, "rows": [row]}

    def profile():
        return [
            {
                "profile_id": "sha256:" + "e" * 64 if knobs.drift else HASH,
                "operation": "strategy.run",
                "execution_environment_id": v.source_identity,
                "dispatch_enabled": True,
                "isolation": {"wall_seconds": 60, "memory_mb": 256},
            }
        ]

    def quality(_):
        if not knobs.input_ready:
            from app.application.quant_gateway import QuantDatasetNotReadyError

            raise QuantDatasetNotReadyError("固定数据未满足公开就绪策略。")
        return {}

    def service():
        with Session(database) as db:
            apps = SimpleNamespace(
                db=db,
                versions=SimpleNamespace(
                    owner=knobs.owner,
                    can_manage=knobs.editor,
                    execution_receipt=lambda *args, **kwargs: v,
                ),
                principal=CatalogPrincipal(f"user:{knobs.owner}", frozenset({"researcher"})),
                get=load,
                preflight=lambda plan: StrategyPreflight.freeze(plan, template.snapshot),
                configurations=SimpleNamespace(get=lambda *args, **kwargs: {}),
                gateway=SimpleNamespace(require_dataset_ready=quality),
            )
            yield AutomationPlans(apps, Browser(), profile)

    monkeypatch.setattr(
        "app.application.automation_plans.inspection_request", lambda frozen: frozen
    )
    monkeypatch.setattr(
        "app.application.automation_plans.validate_report", lambda frozen, report: None
    )
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[automation_plans] = service
    with TestClient(app) as client:
        yield client, knobs, body


def test_启停修订幂等并隔离本人记录(database, fixture_app):
    client, knobs, body = fixture_app
    created = client.post(PATH, json=body)
    assert created.status_code == 200, created.text
    record = created.json()
    assert record["enabled"] is False and record["revision"] == 1
    assert client.post(PATH, json=body).json() == record
    url = f"{PATH}/{record['id']}/availability"
    enabled = client.put(url, json={"enabled": True, "revision": 1}).json()
    assert enabled["enabled"] is True and enabled["revision"] == 2
    assert client.get(f"{PATH}/{record['id']}").json() == enabled
    assert client.get(PATH, params={"enabled": True, "limit": 1}).json()["items"] == [enabled]
    assert client.get(PATH, params={"enabled": False}).json()["items"] == []
    assert client.get(PATH, params={"limit": 21}).status_code == 422
    assert client.put(url, json={"enabled": False, "revision": 1}).status_code == 409
    knobs.drift = True
    disabled = client.put(url, json={"enabled": False, "revision": 2}).json()
    assert disabled["enabled"] is False and disabled["revision"] == 3
    assert client.put(url, json={"enabled": True, "revision": 3}).status_code == 409
    knobs.owner = "bob"
    assert client.get(PATH).json()["items"] == []
    assert client.get(f"{PATH}/{record['id']}").status_code == 404
    assert client.get(f"{PATH}/{record['id']}/notices").status_code == 404
    assert client.put(url, json={"enabled": False, "revision": 3}).status_code == 404
    assert client.post(PATH, json=body).status_code == 404
    knobs.editor = False
    assert client.post(PATH, json=body).status_code == 403
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(AuditLog)) == 3
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0


def test_按本地窗口和固定日历预检且只返回计算请求(database, fixture_app):
    client, knobs, body = fixture_app
    plan_id = client.post(PATH, json=body).json()["id"]
    base = f"{PATH}/{plan_id}"

    def preview(at, expected):
        response = client.post(f"{base}/preview", json={"at": at})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["outcome"] == expected, result
        assert (result["request"] is not None) == (expected == "ready")
        return result

    preview("2026-09-23T08:00:00Z", "disabled")
    client.put(f"{base}/availability", json={"enabled": True, "revision": 1})
    preview("2026-09-23T07:59:00Z", "before_window")
    preview("2026-09-23T09:00:00Z", "deadline_passed")
    assert knobs.seen == []
    preview("2026-09-22T08:00:00Z", "calendar_unavailable")
    preview("2026-09-24T08:00:00Z", "calendar_unavailable")
    preview("2026-09-26T08:00:00Z", "market_closed")
    preview("2026-09-25T08:00:00Z", "data_stale")
    knobs.input_ready = False
    preview("2026-09-23T08:00:00Z", "input_not_ready")
    knobs.input_ready = True
    request = preview("2026-09-23T08:00:00Z", "ready")["request"]
    assert request["plan_id"] == plan_id and request["revision"] == 2
    assert request["strategy_plan"]["logical_time"] == "2026-09-23T08:00:00Z"
    assert request["profile_id"] == HASH
    knobs.drift = True
    preview("2026-09-23T08:00:00Z", "environment_unavailable")
    with Session(database) as db:
        assert db.scalar(select(func.count()).select_from(ProgramRunRecord)) == 0
        assert db.scalar(select(func.count()).select_from(StrategyExecutionApplication)) == 1


def test_校验频率预算和计算用途(fixture_app):
    client, knobs, body = fixture_app
    for changes in (
        {"timezone": "America/New_York"},
        {"deadline": "16:00"},
        {"budget": {"wall_seconds": 59, "memory_mb": 256}},
        {"input_policy": "latest"},
        {"calendar_version_id": "sha256:" + "c" * 64},
        {"broker": "live"},
        {"frequency": "weekly"},
        {"frequency": "weekly", "weekday": 6},
    ):
        response = client.post(PATH, json={**body, **changes})
        assert response.status_code == 422, response.text
    plan_id = client.post(PATH, json={**body, "frequency": "weekly", "weekday": 1}).json()["id"]
    base = f"{PATH}/{plan_id}"
    client.put(f"{base}/availability", json={"enabled": True, "revision": 1})
    response = client.post(f"{base}/preview", json={"at": "2026-09-23T16:30:00+08:00"})
    assert response.json()["outcome"] == "off_schedule"
    assert knobs.seen == []
