#!/usr/bin/env python3
"""使用实际受限容器验证边界；所有故障载荷仅存在于独立临时源码目录。"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/api"))


def main() -> None:
    from app.application.program_run_worker import CancellationRequested
    from app.infrastructure.program_runs.catalog import FixedEnvironmentCatalog
    from app.infrastructure.program_runs.isolation import POLICY, DockerSandbox

    results = {}
    profile = FixedEnvironmentCatalog().entries()[0]
    fixture = (ROOT / "apps/api/tests/fixtures/wealth_os/quant_candidate/risk.json").read_text()
    namespace = "wealth-os-s06-" + uuid4().hex[:10]
    run_id = "isolation-probe"
    with tempfile.TemporaryDirectory(prefix="wealth-os-s06-") as directory:
        source = Path(directory)
        module = source / "app/infrastructure/program_runs"
        module.mkdir(parents=True)
        shutil.copy(ROOT / "apps/api/app/infrastructure/program_runs/container_entry.py", module)
        policy = {**POLICY, "wall_seconds": 3, "cpu_seconds": 1, "pids": 16}
        sandbox = DockerSandbox(source=source, namespace=namespace, policy=policy)
        record = SimpleNamespace(
            run=SimpleNamespace(run_id=run_id),
            input_json=fixture,
            environment_json=json.dumps({**profile, "isolation": policy}),
        )
        cases = {
            "read_only_and_private_directory": """import pathlib,json
for p in [
 "/app/apps/api/app/escape", "/wealth-quant/src/escape",
 "/candidate/escape", "/another-run/escape"
]:
 try: pathlib.Path(p).write_text("forbidden")
 except OSError: pass
 else: raise RuntimeError("可越界写入")
assert not pathlib.Path("/candidate/storage/work/other-run-secret").exists()
pathlib.Path("/candidate/storage/work/own").write_text("ok")
print(json.dumps({"error":"input_invalid"}))
""",
            "invalid_output": "print('not-json')\n",
            "memory": "x = bytearray(512 * 1024 * 1024)\n",
            "cpu": "while True: pass\n",
            "output": 'import os\nwhile True: os.write(1,b"x"*8192)\n',
            "wall_and_descendants": (
                "import os,time\nif os.fork()==0:\n"
                " while True: time.sleep(1)\nwhile True: time.sleep(1)\n"
            ),
            "pids": """import subprocess,json
children=[]
try:
 for _ in range(40):
  children.append(subprocess.Popen(
   ["/app/infra/quant-development/.venv/bin/python","-c","import time;time.sleep(60)"],
   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
except OSError:
 assert len(children)<16
 print(json.dumps({"error":"input_invalid"}))
else: raise RuntimeError("进程数未限制")
""",
        }
        expected = {
            "read_only_and_private_directory": {"input_invalid"},
            "invalid_output": {"execution_failed"},
            "memory": {"memory_limit", "resource_limit"},
            "cpu": {"resource_limit"},
            "output": {"output_limit"},
            "wall_and_descendants": {"execution_timeout"},
            "pids": {"input_invalid"},
        }
        try:
            for name, body in cases.items():
                compile(body, name, "exec")
                case_source = source / name
                case_module = case_source / "app/infrastructure/program_runs"
                case_module.mkdir(parents=True)
                shutil.copy(
                    ROOT / "apps/api/app/infrastructure/program_runs/container_entry.py",
                    case_module,
                )
                (case_module / "child.py").write_text(body)
                sandbox.source = case_source
                started = time.monotonic()
                result = sandbox.execute(record, lambda: None)
                assert result["error"] in expected[name], (name, result)
                assert result["isolation"]["reclaimed"]
                assert time.monotonic() - started < 12
                results[name] = result
            first = sandbox.create(run_id)
            second = sandbox.create(run_id)
            assert first and second and sandbox.create(run_id) is None
            config = sandbox.inspect(first)
            assert config["HostConfig"]["NetworkMode"] == "none"
            assert config["HostConfig"]["ReadonlyRootfs"]
            assert config["HostConfig"]["Memory"] == 256 * 1024**2
            assert config["HostConfig"]["NanoCpus"] == 1000000000
            sandbox.cleanup_run(run_id)
            results["concurrency"] = {"slots": 2, "third_create": "rejected"}
            sandbox.source = source / "wall_and_descendants"
            started = time.monotonic()

            def cancel():
                if time.monotonic() - started > 1:
                    raise CancellationRequested("探针取消")

            result = sandbox.execute(record, cancel)
            assert result["error"] == "execution_cancelled", result
            results["cancel"] = result
            code = """import json,sys
from pathlib import Path
from types import SimpleNamespace
from app.infrastructure.program_runs.isolation import DockerSandbox
p=json.load(sys.stdin)
r=SimpleNamespace(run=SimpleNamespace(run_id=p['run']),input_json=p['input'],environment_json=p['environment'])
DockerSandbox(source=Path(p['source']),namespace=p['namespace'],policy=p['policy']).execute(r,lambda:None)
"""
            worker = subprocess.Popen(
                [sys.executable, "-c", code],
                cwd=ROOT / "apps/api",
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            try:
                assert worker.stdin
                worker.stdin.write(
                    json.dumps(
                        {
                            "run": run_id,
                            "input": fixture,
                            "environment": record.environment_json,
                            "source": str(sandbox.source),
                            "namespace": namespace,
                            "policy": policy,
                        }
                    )
                )
                worker.stdin.close()
                for _ in range(100):
                    ids = sandbox.docker(
                        "ps", "-q", "--filter", f"label=wealth-os.sandbox={namespace}"
                    ).stdout.split()
                    if ids:
                        break
                    time.sleep(0.05)
                assert ids
                worker.kill()
                worker.wait()
                deadline = time.monotonic() + 8
                while sandbox.inspect(ids[0])["State"]["Running"]:
                    assert time.monotonic() < deadline
                    time.sleep(0.1)
                sandbox.cleanup_run(run_id)
                results["worker_sigkill"] = {"container_self_terminated": True, "reclaimed": True}
            finally:
                if worker.poll() is None:
                    worker.kill()
                worker.wait()
        finally:
            sandbox.cleanup_run(run_id)
    # 最后复用真实 Gateway，而非故障载荷。
    real = SimpleNamespace(
        run=SimpleNamespace(run_id="golden"),
        input_json=fixture,
        environment_json=json.dumps(profile),
    )
    result = DockerSandbox(namespace=namespace).execute(real, lambda: None)
    assert result["result"]["daily_variance"] == 0.00033600000000000004, result
    results["golden"] = result
    from app.domain.risk_execution import freeze_risk_input

    assets = [str(i).zfill(2) + "测" * 77 + "🌟" for i in range(64)]
    large = freeze_risk_input(
        {a: {b: 0.0004 if a == b else 0.0 for b in assets} for a in assets},
        {a: 1 / 64 for a in assets},
        252,
    )
    real.input_json = large
    large_result = DockerSandbox(namespace=namespace).execute(real, lambda: None)
    assert len(large_result["result"]["variance_contributions"]) == 64, large_result
    results["max_unicode_input"] = {"assets": 64, "bytes": len(large.encode()), "passed": True}
    Path(sys.argv[1]).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print("S06 真实容器资源、取消、Worker 丢失和黄金样本检查通过。")


if __name__ == "__main__":
    main()
