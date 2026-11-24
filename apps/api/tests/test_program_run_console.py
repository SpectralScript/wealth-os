"""控制台的本人权限、有界分页、脱敏、时间语义及索引迁移。"""

import base64
import runpy
from datetime import UTC, timedelta
from pathlib import Path

import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.application.program_run_console import summary
from app.application.program_runs import submit_execution
from app.core.time import now_china
from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
from app.infrastructure.program_runs.repository import SqlExecutionRepository
from app.models import AuditLog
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


def test固定评估索引只返回本人运行与冻结周期(database):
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


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 51},
        {"status": "INVALID"},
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

    from app.domain.program_run import FailureCategory, Lease, RunFailure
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
