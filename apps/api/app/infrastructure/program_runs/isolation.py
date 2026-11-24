"""仅由宿主调用的 Docker 隔离边界；没有本地无隔离降级路径。"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.application.program_run_worker import CancellationRequested
from app.application.program_runs import ExecutionRecord
from app.infrastructure.program_runs.process import validate_record_response
from app.infrastructure.wealth_quant.source import source_root

LABEL = "wealth-os.program-run"
API_ROOT = Path(__file__).resolve().parents[3]
POLICY = {
    "engine": "docker",
    "image": "sha256:fd1450e55576d38425190953ebbb21a2ee69c4f7ce35e550dda9bd08f0e0fc3b",
    "wall_seconds": 60,
    "cpu_seconds": 10,
    "cpus": 1,
    "memory_mb": 256,
    "pids": 32,
    "scratch_mb": 32,
    "output_bytes": 32768,
    "file_bytes": 8 * 1024 * 1024,
    "slots": 2,
}


class IsolationUnavailable(RuntimeError):
    """隔离边界或退出确认不可用，不得声称任务已经终止。"""


class DockerSandbox:
    def __init__(
        self,
        *,
        source: Path = API_ROOT,
        namespace: str = "wealth-os-risk",
        policy: dict[str, Any] | None = None,
        storage: Path | None = None,
        storage_readonly: bool = False,
        artifact_request: dict[str, Any] | None = None,
        preparation_workspace: Path | None = None,
        preparation_key: str = "",
        dataset_workspace: Path | None = None,
        dataset_key: str = "",
        dataset_readonly: bool = False,
        input_workspaces: dict[str, Path] | None = None,
        strategy_datasets: dict[str, Path] | None = None,
        strategy_packages: Path | None = None,
    ):
        if not re.fullmatch(r"[a-z0-9-]{1,48}", namespace):
            raise ValueError("隔离命名空间无效。")
        self.quant_source = source_root()
        self.storage = storage
        self.storage_readonly = storage_readonly
        self.artifact_request = artifact_request
        if bool(preparation_workspace) != bool(re.fullmatch(r"[0-9a-f]{64}", preparation_key)):
            raise ValueError("准备目录须绑定有效的冻结身份。")
        self.preparation_workspace = preparation_workspace
        self.preparation_key = preparation_key
        if bool(dataset_workspace) != bool(re.fullmatch(r"[0-9a-f]{64}", dataset_key)):
            raise ValueError("Dataset 输出目录须绑定冻结身份。")
        if any(
            not re.fullmatch(r"[0-9a-f]{64}", key)
            for key in (*(input_workspaces or {}), *(strategy_datasets or {}))
        ):
            raise ValueError("Dataset 输入目录身份无效。")
        self.dataset_workspace, self.dataset_key = dataset_workspace, dataset_key
        self.dataset_readonly = dataset_readonly
        self.input_workspaces = dict(input_workspaces or {})
        self.strategy_datasets = dict(strategy_datasets or {})
        self.strategy_packages = strategy_packages
        self.source = source.resolve()
        self.namespace = namespace
        self.policy = dict(POLICY if policy is None else policy)

    def docker(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(
                ["docker", *args], capture_output=True, text=True, timeout=15, check=check
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise IsolationUnavailable("容器控制或退出确认不可用。") from error

    def source_mounts(self) -> list[str]:
        """只借用源码和 commit 所需元数据，不把相邻工程的凭证或运行数据挂入沙箱。"""
        root = self.quant_source
        git = root / ".git"
        if git.is_file():
            git = (root / git.read_text().strip().removeprefix("gitdir: ")).resolve()
        head = (git / "HEAD").read_text().strip()
        files = {
            "src": root / "src",
            "pyproject.toml": root / "pyproject.toml",
            ".git/HEAD": git / "HEAD",
        }
        if head.startswith("ref: "):
            ref = head.removeprefix("ref: ")
            if not re.fullmatch(r"refs/[A-Za-z0-9._/-]+", ref) or ".." in ref.split("/"):
                raise IsolationUnavailable("源码分支引用格式无效。")
            common = (
                (git / (git / "commondir").read_text().strip()).resolve()
                if (git / "commondir").is_file()
                else git
            )
            found = next((p for p in (git / ref, common / ref) if p.is_file()), None)
            if found:
                files[".git/" + ref] = found
            else:
                files[".git/packed-refs"] = common / "packed-refs"
        return [
            arg
            for relative, path in files.items()
            for arg in ("--mount", f"type=bind,src={path},dst=/wealth-quant/{relative},readonly")
        ]

    def create(self, run_id: str) -> str | None:
        p = self.policy
        for slot in range(p["slots"]):
            result = self.docker(
                "create",
                "--name",
                f"{self.namespace}-{slot}",
                "--label",
                f"{LABEL}={run_id}",
                "--label",
                f"wealth-os.sandbox={self.namespace}",
                "--network",
                "none",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges",
                "--user",
                "10001:10001",
                "--memory",
                f"{p['memory_mb']}m",
                "--memory-swap",
                f"{p['memory_mb']}m",
                "--cpus",
                str(p["cpus"]),
                "--pids-limit",
                str(p["pids"]),
                "--ulimit",
                "nofile=64:64",
                "--init",
                "--log-driver",
                "none",
                "--tmpfs",
                f"/candidate/storage:rw,noexec,nosuid,size={p['scratch_mb']}m,uid=10001,gid=10001,mode=700",
                "--mount",
                f"type=bind,src={self.source / 'app'},dst=/app/apps/api/app,readonly",
                *self.source_mounts(),
                "--mount",
                f"type=bind,src={API_ROOT.parents[1] / 'infra/quant-development/uv.lock'},"
                "dst=/app/infra/quant-development/uv.lock,readonly",
                "--workdir",
                "/candidate/storage",
                "--entrypoint",
                "/app/infra/quant-development/.venv/bin/python",
                *(
                    [
                        "--mount",
                        f"type=bind,src={self.dataset_workspace},dst=/data-root/datasets/{self.dataset_key}"
                        + (",readonly" if self.dataset_readonly else ""),
                    ]
                    if self.dataset_workspace
                    else []
                ),
                *[
                    arg
                    for key, path in sorted(self.strategy_datasets.items())
                    for arg in (
                        "--mount",
                        f"type=bind,src={path},dst=/data-root/datasets/{key},readonly",
                    )
                ],
                *(
                    [
                        "--mount",
                        f"type=bind,src={self.strategy_packages},dst=/strategy-packages,readonly",
                    ]
                    if self.strategy_packages
                    else []
                ),
                *[
                    arg
                    for key, path in sorted(self.input_workspaces.items())
                    for arg in (
                        "--mount",
                        f"type=bind,src={path},dst=/data-root/preparations/{key},readonly",
                    )
                ],
                *(
                    [
                        "--mount",
                        f"type=bind,src={self.preparation_workspace},dst=/data-root/preparations/{self.preparation_key}",
                    ]
                    if self.preparation_workspace
                    else []
                ),
                *(
                    [
                        "--mount",
                        f"type=bind,src={self.storage},dst=/result-store"
                        + (",readonly" if self.storage_readonly else ""),
                    ]
                    if self.storage
                    else []
                ),
                "-i",
                p["image"],
                "-I",
                "-B",
                "/app/apps/api/app/infrastructure/program_runs/container_entry.py",
                check=False,
            )
            if result.returncode == 0:
                return result.stdout.strip()
            # 只将已占用固定槽位视为容量不足，其他创建失败不降级运行。
            if "is already in use" not in result.stderr:
                raise IsolationUnavailable("无法建立容器资源边界。")
        return None

    def inspect(self, identifier: str) -> dict[str, Any]:
        return dict(json.loads(self.docker("inspect", identifier).stdout)[0])

    def remove(self, identifier: str) -> None:
        initial = self.docker("inspect", identifier, check=False)
        if initial.returncode != 0 and "no such" in initial.stderr.lower():
            return
        self.docker("rm", "-f", identifier)
        result = self.docker("inspect", identifier, check=False)
        if result.returncode == 0 or "no such" not in result.stderr.lower():
            raise IsolationUnavailable("容器退出或资源回收尚未确认。")

    def cleanup_run(self, run_id: str) -> bool:
        ids = self.docker(
            "ps",
            "-aq",
            "--filter",
            f"label=wealth-os.sandbox={self.namespace}",
            "--filter",
            f"label={LABEL}={run_id}",
        ).stdout.split()
        for identifier in ids:
            self.remove(identifier)
        return True

    def execute(self, record: ExecutionRecord, pulse: Callable[[], None]) -> dict[str, Any]:
        profile = json.loads(record.environment_json)
        entry = self.source / "app/infrastructure/program_runs/container_entry.py"
        if (
            profile.get("isolation") != self.policy
            or not entry.is_file()
            or hashlib.sha256(entry.read_bytes()).hexdigest()
            != profile.get("isolation_entry_sha256")
        ):
            return {"error": "environment_mismatch"}
        identifier = None
        started = time.monotonic()
        try:
            while identifier is None:
                pulse()
                identifier = self.create(record.run.run_id)
                if identifier is None:
                    if time.monotonic() - started > self.policy["wall_seconds"]:
                        return {
                            "error": "capacity_unavailable",
                            "isolation": {"exit_confirmed": True, "reclaimed": True},
                        }
                    time.sleep(0.2)
            payload = json.dumps(
                {
                    "input": json.loads(record.input_json),
                    "environment": profile,
                    **(
                        {"artifact_request": self.artifact_request} if self.artifact_request else {}
                    ),
                },
                ensure_ascii=False,
            )
            process = subprocess.Popen(
                ["docker", "start", "-ai", identifier],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            try:
                first = True
                while True:
                    try:
                        output, _ = process.communicate(payload if first else None, timeout=1)
                        break
                    except subprocess.TimeoutExpired:
                        first = False
                        pulse()
                        if time.monotonic() - started > self.policy["wall_seconds"] + 5:
                            output = '{"error":"execution_timeout"}'
                            break
                state = self.inspect(identifier)["State"]
                if state["OOMKilled"]:
                    response: dict[str, Any] = {"error": "memory_limit"}
                elif len(output) > self.policy["output_bytes"]:
                    response = {"error": "output_limit"}
                else:
                    try:
                        response = (
                            json.loads(output) if output.strip() else {"error": "resource_limit"}
                        )
                        validate_record_response(response, record)
                    except (ValueError, TypeError):
                        response = {"error": "execution_failed"}
            finally:
                try:
                    self.remove(identifier)
                finally:
                    if process.poll() is None:
                        process.kill()
                    process.wait()
            response["isolation"] = {
                "container_id": identifier,
                "exit_confirmed": True,
                "reclaimed": True,
            }
            identifier = None
            return response
        except CancellationRequested:
            if identifier:
                self.remove(identifier)
                identifier = None
            return {
                "error": "execution_cancelled",
                "isolation": {"exit_confirmed": True, "reclaimed": True},
            }
        finally:
            if identifier:
                self.remove(identifier)
