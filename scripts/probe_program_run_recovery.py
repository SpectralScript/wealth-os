#!/usr/bin/env python3
"""用 S07 原始字节和临时服务验证 S08 的真实 Worker 恢复、重跑与投影修复。"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps/api"
sys.path.insert(0, str(API))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--broker-url", required=True, help="仅允许独立空白测试 Redis。"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    python = sys.executable
    with socket.socket() as port_socket:
        port_socket.bind(("127.0.0.1", 0))
        port = port_socket.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="wealth-os-s08-") as directory:
        temp = Path(directory).resolve()
        result_root = temp / "results"
        result_root.mkdir(mode=0o700)
        env = {
            **os.environ,
            "DATABASE_URL": f"sqlite:///{temp / 'probe.db'}",
            "REDIS_URL": args.broker_url,
            "PROGRAM_RUN_DISPATCH_ENABLED": "true",
            "PROGRAM_RUN_RESULT_ROOT": str(result_root),
            "JWT_SECRET_KEY": "s08-disposable-local-probe-secret-12345",
            "CELERY_RESEARCH_QUEUE": "s08-research",
        }
        subprocess.run(
            [python, "-m", "alembic", "upgrade", "head"],
            cwd=API,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        processes = []
        with (temp / "process.log").open("w+") as log:
            try:
                for command in (
                    [
                        python,
                        "-m",
                        "uvicorn",
                        "app.main:create_app",
                        "--factory",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        str(port),
                    ],
                    [
                        python,
                        "-m",
                        "celery",
                        "-A",
                        "app.workers.celery_app:celery_app",
                        "worker",
                        "--pool=solo",
                        "--concurrency=1",
                        "-Q",
                        "s08-research",
                        "--without-gossip",
                        "--without-mingle",
                    ],
                    [
                        python,
                        "-m",
                        "celery",
                        "-A",
                        "app.workers.celery_app:celery_app",
                        "beat",
                        "--schedule",
                        str(temp / "beat"),
                    ],
                ):
                    processes.append(
                        subprocess.Popen(
                            command, cwd=API, env=env, stdout=log, stderr=log
                        )
                    )
                base = f"http://127.0.0.1:{port}/api/v1"

                def request(path, body=None, key=None):
                    headers = {"Content-Type": "application/json"}
                    if token:
                        headers["Authorization"] = "Bearer " + token
                    if key:
                        headers["Idempotency-Key"] = key
                    req = urllib.request.Request(
                        base + path,
                        None if body is None else json.dumps(body).encode(),
                        headers,
                    )
                    with urllib.request.urlopen(req, timeout=60) as response:
                        return json.load(response)

                token = None
                for _ in range(60):
                    try:
                        urllib.request.urlopen(
                            f"http://127.0.0.1:{port}/openapi.json", timeout=1
                        ).close()
                        break
                    except OSError:
                        time.sleep(0.5)
                token = request(
                    "/auth/register",
                    {
                        "email": "s08@example.com",
                        "password": "S08-local-test-password",
                        "display_name": "S08 验证",
                    },
                )["access_token"]
                from app.application.program_run_worker import claim
                from app.application.program_runs import submit_execution
                from app.core.time import now_china
                from app.domain.execution_identity import canonical
                from app.domain.risk_execution import (
                    ExecutionSubmission,
                    freeze_risk_input,
                )
                from app.infrastructure.program_runs.catalog import (
                    FixedEnvironmentCatalog,
                )
                from app.infrastructure.program_runs.repository import (
                    SqlExecutionRepository,
                )
                from app.models import AuditLog, User
                from app.models.program_run import ProgramRunRecord
                from sqlalchemy import create_engine, func, select, update
                from sqlalchemy.orm import Session

                engine = create_engine(env["DATABASE_URL"])
                with Session(engine) as db:
                    owner = db.scalar(
                        select(User.id).where(User.email == "s08@example.com")
                    )
                fixture = API / "tests/fixtures/wealth_os/risk_result_store"
                golden = json.loads((fixture / "golden-entry.json").read_text())
                golden_id = golden["run"]["run_id"]
                shutil.copytree(fixture / golden_id, result_root / golden_id)
                (result_root / golden_id).chmod(0o700)
                receipt = json.loads(
                    (result_root / golden_id / "receipt.json").read_text()
                )

                class SeedRepository(SqlExecutionRepository):
                    forced_id = None

                    def commit(self):
                        pass

                    def insert(self, record):
                        if self.forced_id:
                            record = replace(
                                record, run=replace(record.run, run_id=self.forced_id)
                            )
                        return super().insert(record)

                class GoldenCatalog:
                    def resolve(self, profile_id):
                        assert profile_id == golden["environment"]["profile_id"]
                        return canonical(golden["environment"])

                def seed(value, catalog, *, key, now, queue, forced_id=None):
                    with Session(engine) as db:
                        repo = SeedRepository(db)
                        repo.forced_id = forced_id
                        record, _ = submit_execution(
                            repo,
                            catalog,
                            owner=owner,
                            active=True,
                            command=ExecutionSubmission(
                                freeze_risk_input(
                                    value["covariance"],
                                    value["weights"],
                                    value["annualization_factor"],
                                ),
                                value["environment_profile_id"],
                                key,
                                value.get("persist_result", False),
                            ),
                            now=now,
                            queue=queue,
                        )
                        claim(
                            repo,
                            record.run.run_id,
                            "lost-token",
                            "lost-worker",
                            now + timedelta(seconds=1),
                        )
                        db.commit()
                        return record

                old = seed(
                    golden["input"],
                    GoldenCatalog(),
                    key="golden-risk",
                    now=datetime.fromisoformat(golden["run"]["created_at"]),
                    queue="s07-research",
                    forced_id=golden_id,
                )
                assert old.run.fingerprint == golden["run"]["fingerprint"]
                assert old.request_hash == receipt["request_hash"]
                profile = request("/program-runs/environments")[0]
                body = {
                    **golden["input"],
                    "environment_profile_id": profile["profile_id"],
                    "persist_result": False,
                }
                memory = seed(
                    body,
                    FixedEnvironmentCatalog(),
                    key="memory-lost",
                    now=now_china() - timedelta(seconds=60),
                    queue="s08-research",
                )

                def wait(run_id):
                    for _ in range(160):
                        value = request("/program-runs/" + run_id)
                        if value["run"]["status"] in {
                            "SUCCEEDED",
                            "FAILED",
                            "CANCELLED",
                        }:
                            return value
                        time.sleep(0.5)
                    raise AssertionError("运行未在等待预算内进入终态")

                restored = wait(golden_id)
                assert restored["run"]["status"] == "SUCCEEDED", restored
                assert len(restored["run"]["attempts"]) == 1
                assert restored["recovery_attempts"] == 1
                persisted = request("/program-runs/" + golden_id + "/result")
                assert persisted["reference"] == golden["reference"]
                assert persisted["result"] == restored["result_projection"]
                retried = wait(memory.run.run_id)
                assert retried["run"]["status"] == "SUCCEEDED", retried
                assert len(retried["run"]["attempts"]) == 2
                assert retried["run"]["failures"][0]["code"] == "worker_lease_expired"
                assert retried["run"]["fingerprint"] == memory.run.fingerprint
                assert retried["environment_snapshot"] == json.loads(
                    memory.environment_json
                )
                assert retried["result_projection"] == persisted["result"]
                version = restored["run"]["lock_version"]
                with Session(engine) as db:
                    db.execute(
                        update(ProgramRunRecord)
                        .where(ProgramRunRecord.id == golden_id)
                        .values(result_projection=None)
                    )
                    db.commit()
                repaired = request(
                    "/program-runs/" + golden_id + "/restore-result",
                    {"expected_version": version},
                )
                assert (
                    repaired["result_projection"] == persisted["result"]
                    and not repaired["reused"]
                )
                assert repaired["run"] == restored["run"]
                assert request(
                    "/program-runs/" + golden_id + "/restore-result",
                    {"expected_version": version},
                )["reused"]
                cancelled = request("/program-runs", body, "cancel-before-dispatch")
                parent_id = cancelled["run"]["run_id"]
                cancelled = request(
                    "/program-runs/" + parent_id + "/cancel",
                    {
                        "request_id": "stop",
                        "reason": "验证本人重试",
                        "expected_version": 1,
                    },
                )
                assert cancelled["run"]["status"] == "CANCELLED"
                retry_body = {"expected_version": cancelled["run"]["lock_version"]}
                child = request(
                    "/program-runs/" + parent_id + "/retry", retry_body, "retry-once"
                )
                child_id = child["run"]["run_id"]
                assert (
                    request(
                        "/program-runs/" + parent_id + "/retry",
                        retry_body,
                        "retry-once",
                    )["run"]["run_id"]
                    == child_id
                )
                assert child["run"]["retry_of_run_id"] == parent_id
                assert child["run"]["fingerprint"] == cancelled["run"]["fingerprint"]
                assert wait(child_id)["run"]["status"] == "SUCCEEDED"
                assert request("/program-runs/" + parent_id)["run"] == cancelled["run"]
                subprocess.run(
                    [
                        python,
                        "-c",
                        (
                            "from app.workers.dispatcher import CeleryJobDispatcher; import sys; "
                            "d=CeleryJobDispatcher(); "
                            "[d.dispatch_program_run(r, 's08-research') for r in sys.argv[1:]]"
                        ),
                        golden_id,
                        memory.run.run_id,
                        child_id,
                    ],
                    cwd=API,
                    env=env,
                    check=True,
                )
                time.sleep(2)
                with Session(engine) as db:

                    def audits(run_id, action):
                        return db.scalar(
                            select(func.count())
                            .select_from(AuditLog)
                            .where(
                                AuditLog.entity_id == run_id,
                                AuditLog.action == action,
                            )
                        )

                    counts = {
                        "saved_recovery": audits(
                            golden_id, "program_run.recovery_received"
                        ),
                        "saved_computations": audits(golden_id, "program_run.received"),
                        "memory_received": audits(
                            memory.run.run_id, "program_run.received"
                        ),
                        "projection_repaired": audits(
                            golden_id, "program_run.projection_restored"
                        ),
                        "child_received": audits(child_id, "program_run.received"),
                    }
                    assert counts == {
                        "saved_recovery": 1,
                        "saved_computations": 0,
                        "memory_received": 1,
                        "projection_repaired": 1,
                        "child_received": 1,
                    }, counts
                output = {
                    "status": "passed",
                    "profile_id": profile["profile_id"],
                    "environment_id": profile["execution_environment_id"],
                    "s07_fixed_run_id": golden_id,
                    "reference": persisted["reference"],
                    "persisted_attempts": len(restored["run"]["attempts"]),
                    "memory_run_id": memory.run.run_id,
                    "memory_attempts": 2,
                    "manual_retry_run_id": child_id,
                    "manual_retry_parent_id": parent_id,
                    "terminal_unchanged_after_projection_repair": repaired["run"]
                    == restored["run"],
                    "audit_counts_after_duplicate_delivery": counts,
                    "transport": (
                        "HTTP -> transaction outbox -> Redis -> Celery Worker -> isolated Gateway"
                    ),
                    "interruption_injection": "按故障窗口种入过期租约与已落盘字节；未模拟宿主断电",
                    "release_admitted": False,
                }
                args.output.write_text(
                    json.dumps(output, ensure_ascii=False, indent=2) + "\n"
                )
                print("S08 真实 Worker 原引用恢复、内存重跑、本人重试和投影修复通过。")
                engine.dispose()
            except Exception:
                log.flush()
                log.seek(0)
                print(log.read()[-12000:])
                raise
            finally:
                for process in reversed(processes):
                    process.terminate()
                for process in processes:
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    main()
