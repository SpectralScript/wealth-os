"""控制台的本人权限、有界分页、脱敏、时间语义及索引迁移。"""

import base64
import runpy
from datetime import UTC, timedelta
from pathlib import Path

import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.application.program_run_console import summary
from app.application.program_runs import ExecutionForbiddenError, submit_execution
from app.core.time import now_china
from app.domain.program_run import FailureCategory, Lease, RunFailure
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.models import AuditLog
from app.models.program_run import ProgramRunRecord
from tests.test_program_run_execution import client_for, command

pytest_plugins = ["tests.test_program_run_execution"]


def seed(engine, key="one", now=None, owner="alice"):
    with Session(engine) as db:
        return submit_execution(
            SqlExecutionRepository(db),
            FixedEnvironmentCatalog(),
            owner=owner,
            active=True,
            command=command(key),
            now=now or now_china(),
            queue="research",
        )[0]


def test_owned_pagination_stable_during_new_submission_and_no_snapshot_leak(database):
    now = now_china()
    records = [seed(database, f"page-{i}", now + timedelta(seconds=i)) for i in range(4)]
    seed(database, "other", now + timedelta(seconds=9), owner="bob")
    with client_for(database) as client:
        page = client.get("/api/v1/program-runs?limit=2").json()
        assert [r["run_id"] for r in page["items"]] == [
            records[3].run.run_id,
            records[2].run.run_id,
        ]
        seed(database, "new", now + timedelta(seconds=10))
        next_page = client.get(
            "/api/v1/program-runs", params={"limit": 2, "before": page["next_cursor"]}
        ).json()
        assert [r["run_id"] for r in next_page["items"]] == [
            records[1].run.run_id,
            records[0].run.run_id,
        ]
        assert next_page["next_cursor"] is None
        assert client.get("/api/v1/program-runs?status=FAILED").json()["items"] == []
        assert "input_snapshot" not in str(page) and "environment_json" not in str(page)
    with client_for(database, active=False) as client:
        assert client.get("/api/v1/program-runs").status_code == 403


def test_工作台保存结果遵循原运行授权且分页可继续(database, monkeypatch):
    from app.domain.program_run import Lease

    now = now_china()
    records = {
        key: seed(database, key, now + timedelta(seconds=index), owner=owner)
        for index, (key, owner) in enumerate(
            (("visible", "alice"), ("revoked", "alice"), ("missing", "alice"), ("other", "bob"))
        )
    }
    with Session(database) as db, db.begin():
        repository = SqlExecutionRepository(db)
        for key, record in records.items():
            run = record.run
            at = run.created_at + timedelta(seconds=1)
            claimed = run.claim_current_attempt(
                lease=Lease("worker", "a" * 64, at, at + timedelta(minutes=1), at),
                occurred_at=at,
                expected_version=run.lock_version,
            )
            repository.save_state(claimed, expected_version=run.lock_version)
            succeeded = claimed.succeed(occurred_at=at, expected_version=claimed.lock_version)
            repository.save_state(succeeded, expected_version=claimed.lock_version)
            if key != "missing":
                db.get(ProgramRunRecord, run.run_id).result_reference = {"artifact_hash": "sample"}

    def access(db, record):
        if record.run.run_id == records["revoked"].run.run_id:
            raise ExecutionForbiddenError("来源授权已撤回。")

    monkeypatch.setattr("app.infrastructure.program_runs.console.require_run_result_access", access)
    with client_for(database) as client:
        endpoint = "/api/v1/program-runs"
        first = client.get(endpoint, params={"limit": 2, "readable_results": True}).json()
        assert first["items"] == [] and first["next_cursor"]
        next_page = client.get(
            endpoint, params={"before": first["next_cursor"], "readable_results": True}
        ).json()
        assert [item["run_id"] for item in next_page["items"]] == [records["visible"].run.run_id]
        assert next_page["next_cursor"] is None
        default = client.get(endpoint).json()
        assert [item["run_id"] for item in default["items"]] == [
            records[key].run.run_id for key in ("missing", "revoked", "visible")
        ]


def test固定评估索引只返回本人运行与冻结周期(database, monkeypatch):
    from app.domain.dataset_readiness import freeze_check_input, freeze_policy
    from app.domain.factor_execution import FactorEvaluationSubmission, freeze_factor_input

    digest = "sha256:" + "a" * 64
    seed(database, "risk-visible")
    catalog = FixedEnvironmentCatalog()
    profile = next(item for item in catalog.entries() if item["operation"] == "factor.evaluate")
    created = []
    for owner, horizon in (("alice", 1), ("alice", 5), ("bob", 5)):
        label = f"forward_adjusted_return_{horizon}d"
        snapshot = {
            "contract": "wealth-os.input-configuration/v3",
            "selection": {
                "symbols": ["000001.SZ", "600000.SH"],
                "universe": "explicit",
                "features": ["book_to_price"],
                "labels": [label],
            },
            "definitions": [
                {"kind": "features", "name": "book_to_price", "definition_hash": digest},
                {"kind": "labels", "name": label, "definition_hash": digest},
            ],
            "readiness_policy": freeze_policy(
                "standard",
                {
                    "minimum_coverage": 0.95,
                    "minimum_eligible_samples_per_year": 1,
                    "require_complete_history": False,
                },
            ),
        }
        check = freeze_check_input("configuration", digest, snapshot, digest, "b" * 64)
        command = FactorEvaluationSubmission(
            freeze_factor_input(
                check, snapshot_id=digest, factor="book_to_price", horizon=horizon, direction=1
            ),
            profile["profile_id"],
            f"evaluation-{horizon}",
        )
        with Session(database) as db:
            record, _ = submit_execution(
                SqlExecutionRepository(db),
                catalog,
                owner=owner,
                active=True,
                command=command,
                now=now_china(),
                queue="research",
            )
        created.append(record.run.run_id)
    with client_for(database) as client:
        one_page = client.get(
            "/api/v1/program-runs", params={"operation": "factor.evaluate", "limit": 1}
        )
        assert one_page.status_code == 200
        page = one_page.json()
        assert [item["run_id"] for item in page["items"]] == [created[1]]
        assert page["items"][0]["factor_evaluation"] == {
            "factor": "book_to_price",
            "horizon": 5,
            "direction": 1,
        }
        older = client.get(
            "/api/v1/program-runs",
            params={"operation": "factor.evaluate", "before": page["next_cursor"]},
        )
        assert [item["run_id"] for item in older.json()["items"]] == [created[0]]
        assert older.json()["items"][0]["factor_evaluation"]["horizon"] == 1
        assert (
            client.get("/api/v1/program-runs", params={"operation": "unknown"}).status_code == 422
        )

        def access(db, record):
            if record.run.run_id == created[1]:
                raise ExecutionForbiddenError("来源授权已撤回。")

        monkeypatch.setattr(
            "app.infrastructure.program_runs.console.require_run_result_access", access
        )
        params = {"scope": "search", "q": "BOOK_TO_PRICE", "limit": 1}
        first = client.get("/api/v1/program-runs", params=params).json()
        assert first["items"] == [] and first["next_cursor"]
        older = client.get(
            "/api/v1/program-runs", params={**params, "before": first["next_cursor"]}
        ).json()
        assert [item["run_id"] for item in older["items"]] == [created[0]]
        assert "input_snapshot" not in str(older) and not older["next_cursor"]
        for term in ("book_to_%", created[2][:8]):
            result = client.get("/api/v1/program-runs", params={**params, "q": term})
            assert result.status_code == 200 and result.json()["items"] == []


def test_待办转交新重试而保留原失败检索(database):
    original = seed(database).run
    at = original.created_at + timedelta(seconds=1)
    with Session(database) as db, db.begin():
        repository = SqlExecutionRepository(db)
        claimed = original.claim_current_attempt(
            lease=Lease("worker", "a" * 64, at, at + timedelta(minutes=1), at),
            occurred_at=at,
            expected_version=original.lock_version,
        )
        repository.save_state(claimed, expected_version=original.lock_version)
        failed = claimed.fail_current_attempt(
            RunFailure(FailureCategory.TIMEOUT, "execution_timeout", "超时", True, at),
            retry=False,
            expected_version=claimed.lock_version,
        )
        repository.save_state(failed, expected_version=claimed.lock_version)

    endpoint = "/api/v1/program-runs"
    with client_for(database, owner="bob") as client:
        assert client.get(endpoint, params={"scope": "attention"}).json()["items"] == []
    with client_for(database) as client:
        pending = client.get(endpoint, params={"scope": "attention"}).json()["items"]
        assert [item["run_id"] for item in pending] == [original.run_id]
        assert pending[0]["can_retry"]
        response = client.post(
            f"{endpoint}/{original.run_id}/retry",
            json={"expected_version": failed.lock_version},
            headers={"Idempotency-Key": "attention-retry"},
        )
        assert response.status_code == 202, response.text
        successor = response.json()["run"]
        assert client.get(endpoint, params={"scope": "attention"}).json()["items"] == []
        history = client.get(
            endpoint, params={"scope": "search", "q": original.run_id.upper(), "status": "FAILED"}
        ).json()
        assert [item["run_id"] for item in history["items"]] == [original.run_id]
        linked = client.get(endpoint, params={"scope": "search", "q": successor["run_id"]}).json()[
            "items"
        ]
        assert linked[0]["retry_of_run_id"] == original.run_id


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 51},
        {"status": "INVALID"},
        {"q": "risk"},
        {"scope": "search", "q": " "},
        {"scope": "search", "q": "risk\tcalculate"},
        {"before": "bad"},
        {"before": base64.urlsafe_b64encode(b"[true,false]").decode()},
    ],
)
def test_console_rejects_invalid_page_parameters(database, params):
    with client_for(database) as client:
        assert client.get("/api/v1/program-runs", params=params).status_code == 422


def test_detail_and_events_hide_runtime_internals_and_raw_messages(database):
    record = seed(database)
    with Session(database) as db:
        db.add(
            AuditLog(
                user_id="alice",
                entity_type="ProgramRun",
                entity_id=record.run.run_id,
                action="program_run.received",
                message="/Users/private/password-secret",
                details={
                    "attempt": 1,
                    "token": "sensitive-token",
                    "locator": "file:/private/secret",
                },
            )
        )
        db.add(
            AuditLog(
                user_id="alice",
                entity_type="ProgramRun",
                entity_id=record.run.run_id,
                action="unknown.action",
                message="不能进入页面",
                details={},
            )
        )
        db.commit()
    prefix = f"/api/v1/program-runs/{record.run.run_id}"
    with client_for(database) as client:
        detail = client.get(prefix + "/console")
        events = client.get(prefix + "/events?limit=1")
        assert detail.status_code == events.status_code == 200
        payload = detail.text + events.text
        assert all(
            secret not in payload
            for secret in (
                "token_hash",
                "code_sha256",
                "sensitive-token",
                "password-secret",
                "file:/private",
                "isolation_entry",
            )
        )
        assert events.json()["items"][0]["attempt_number"] == 1
        assert (
            client.get(
                prefix + "/events", params={"limit": 1, "before": events.json()["next_cursor"]}
            ).json()["items"][0]["code"]
            == "program_run.submitted"
        )
        assert detail.json()["summary"]["phase"] == "queued"
    for owner, active, code in (("bob", True, 404), ("alice", False, 403)):
        with client_for(database, owner, active) as client:
            assert client.get(prefix + "/console").status_code == code
            assert client.get(prefix + "/events").status_code == code


def test_console_projection_is_available_without_http_or_database():
    from dataclasses import replace

    from tests.test_execution_specification import Catalog, MemoryRepository

    now = now_china()
    repo = MemoryRepository()
    record, _ = submit_execution(
        repo, Catalog(), owner="alice", active=True, command=command(), now=now, queue="research"
    )
    run = replace(record.run, max_attempts=2)
    at = now + timedelta(seconds=3)
    run = run.claim_current_attempt(
        lease=Lease("worker", "a" * 64, at, at + timedelta(seconds=30), at),
        occurred_at=at,
        expected_version=1,
    )
    run = run.fail_current_attempt(
        RunFailure(
            FailureCategory.TIMEOUT, "execution_timeout", "超时", True, now + timedelta(seconds=8)
        ),
        retry=True,
        retry_not_before=now + timedelta(seconds=13),
        expected_version=2,
    )
    projection = summary(replace(record, run=run), now + timedelta(seconds=10))
    assert projection["phase"] == "retry_wait" and projection["queue_ms"] == 5000
    assert projection["execution_ms"] == 5000 and projection["can_cancel"]
    assert "progress" not in projection


def test_console_index_migration_preserves_existing_frozen_snapshot(database):
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    record = seed(database, now=now_china().astimezone(UTC))
    revision = runpy.run_path(
        str(
            Path(__file__).resolve().parents[1]
            / "alembic/versions/20261024_0132_program_run_console.py"
        )
    )
    with database.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            revision["downgrade"]()
            revision["upgrade"]()
    with Session(database) as db:
        restored = SqlExecutionRepository(db).get(record.run.run_id)
        assert restored.run == record.run
        assert restored.input_json == record.input_json
    assert "ix_program_runs_owner_created_id" in {
        index["name"] for index in inspect(database).get_indexes("program_runs")
    }
