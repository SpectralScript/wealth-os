#!/usr/bin/env python3
"""在临时数据库与指定专用 broker 上验证真实 HTTP、Beat、平台 Worker 和 S07 受限容器 Gateway。"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps/api"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--broker-url", required=True, help="必须使用独立空白测试 Redis，不能连接现有业务 broker。"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--result-root", type=Path, required=True)
    args = parser.parse_args()
    python = str(API / ".venv/bin/python")
    with socket.socket() as port_socket:
        port_socket.bind(("127.0.0.1", 0))
        port = port_socket.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="wealth-os-s07-") as directory:
        temp = Path(directory)
        env = {
            **os.environ,
            "DATABASE_URL": f"sqlite:///{temp / 'probe.db'}",
            "REDIS_URL": args.broker_url,
            "PROGRAM_RUN_DISPATCH_ENABLED": "true",
            "PROGRAM_RUN_RESULT_ROOT": str(args.result_root.resolve()),
            "JWT_SECRET_KEY": "s07-disposable-local-probe-secret-12345",
            "CELERY_RESEARCH_QUEUE": "s07-research",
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
                commands = [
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
                        "s07-research",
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
                ]
                for command in commands:
                    processes.append(
                        subprocess.Popen(command, cwd=API, env=env, stdout=log, stderr=log)
                    )
                base = f"http://127.0.0.1:{port}/api/v1"

                def request(path, body=None, token=None, key=None):
                    headers = {"Content-Type": "application/json"}
                    if token:
                        headers["Authorization"] = "Bearer " + token
                    if key:
                        headers["Idempotency-Key"] = key
                    req = urllib.request.Request(
                        base + path, None if body is None else json.dumps(body).encode(), headers
                    )
                    with urllib.request.urlopen(req, timeout=5) as response:
                        return json.load(response)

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
                        "email": "s07@example.com",
                        "password": "S07-local-test-password",
                        "display_name": "S07 验证",
                    },
                )["access_token"]
                profiles = request("/program-runs/environments", token=token)
                profile = profiles[0]
                identity = profile["execution_environment_id"]
                sample = json.loads(
                    (API / "tests/fixtures/wealth_os/quant_candidate/risk.json").read_text()
                )
                body = {k: sample[k] for k in ("covariance", "weights", "annualization_factor")}
                body.update(
                    operation="risk.calculate",
                    environment_profile_id=profile["profile_id"],
                    persist_result=True,
                )
                submitted = request("/program-runs", body, token, "golden-risk")
                run_id = submitted["run"]["run_id"]
                assert (
                    request("/program-runs", body, token, "golden-risk")["run"]["run_id"] == run_id
                )
                for _ in range(120):
                    result = request("/program-runs/" + run_id, token=token)
                    if result["run"]["status"] in {"SUCCEEDED", "FAILED"}:
                        break
                    time.sleep(0.5)
                assert result["run"]["status"] == "SUCCEEDED", result
                assert result["dispatch_status"] == "published"
                persisted = request("/program-runs/" + run_id + "/result", token=token)
                assert persisted["result"] == result["result_projection"]
                try:
                    request("/program-runs/" + run_id + "/result?max_bytes=1", token=token)
                except urllib.error.HTTPError as error:
                    assert error.code == 413
                else:
                    raise AssertionError("小预算读取未拒绝")
                input_record = {
                    "run": {
                        k: result["run"][k]
                        for k in (
                            "run_id",
                            "status",
                            "fingerprint",
                            "environment_hash",
                            "configuration_hash",
                            "input_snapshots",
                            "created_at",
                            "finished_at",
                        )
                    },
                    "input": body,
                    "environment": result["environment_snapshot"],
                    "reference": persisted["reference"],
                }
                (args.result_root / "golden-entry.json").write_text(
                    json.dumps(input_record, ensure_ascii=False, indent=2) + "\n"
                )
                assert result["result_projection"]["daily_variance"] == 0.00033600000000000004
                subprocess.run(
                    [
                        python,
                        "-c",
                        (
                            "from app.workers.dispatcher import CeleryJobDispatcher; import sys; "
                            "CeleryJobDispatcher().dispatch_program_run("
                            "sys.argv[1], 's07-research')"
                        ),
                        run_id,
                    ],
                    cwd=API,
                    env=env,
                    check=True,
                )
                time.sleep(2)
                import sqlite3

                with sqlite3.connect(temp / "probe.db") as db:
                    receipts = db.execute(
                        "SELECT COUNT(*) FROM audit_logs WHERE entity_id=? "
                        "AND action='program_run.received'",
                        (run_id,),
                    ).fetchone()[0]
                    assert receipts == 1
                invalid = {
                    **body,
                    "covariance": {"A": {"A": -1.0, "B": 0.0}, "B": {"A": 0.0, "B": -1.0}},
                }
                invalid_run = request("/program-runs", invalid, token, "invalid-risk")["run"][
                    "run_id"
                ]
                for _ in range(80):
                    rejected = request("/program-runs/" + invalid_run, token=token)
                    if rejected["run"]["status"] == "FAILED":
                        break
                    time.sleep(0.5)
                assert rejected["run"]["failures"][-1]["code"] == "input_invalid", rejected
                args.output.write_text(
                    json.dumps(
                        {
                            "status": "passed",
                            "environment_id": identity,
                            "profile_id": profile["profile_id"],
                            "run_status": result["run"]["status"],
                            "attempts": len(result["run"]["attempts"]),
                            "duplicate_receipts": receipts,
                            "invalid_input_code": rejected["run"]["failures"][-1]["code"],
                            "result": result["result_projection"],
                            "public_reference": persisted["reference"],
                            "persistent_run_id": run_id,
                            "transport": (
                                "HTTP -> transaction outbox -> Redis -> "
                                "Celery Worker -> isolated Gateway"
                            ),
                            "release_admitted": False,
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                    + "\n"
                )
                print("S07 真实 HTTP/Redis/Worker 风险闭环通过。")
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
