from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from app.sandbox.protocol import (
    SandboxGatewayExecutionRequest,
    SandboxGatewayExecutionResponse,
    SandboxResearchInput,
    SandboxResearchOutput,
)


class SandboxExecutionError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class SandboxExecution:
    result: dict[str, object]
    stdout_log: str
    stderr_log: str


def execute_research_sandbox(
    request: SandboxResearchInput,
    *,
    execution_id: str,
    backend: str,
    timeout_seconds: int,
    cpu_seconds: int,
    memory_mb: int,
    input_limit_bytes: int,
    output_limit_bytes: int,
    gateway_url: str | None = None,
    gateway_token: str | None = None,
) -> SandboxExecution:
    if backend == "subprocess":
        return execute_in_subprocess(
            request,
            timeout_seconds=timeout_seconds,
            cpu_seconds=cpu_seconds,
            memory_mb=memory_mb,
            input_limit_bytes=input_limit_bytes,
            output_limit_bytes=output_limit_bytes,
        )
    if backend == "gateway":
        if not gateway_url or not gateway_token:
            raise SandboxExecutionError(
                "sandbox_gateway_not_configured",
                "强隔离 Sandbox Gateway 尚未完成地址或凭证配置。",
            )
        return execute_via_gateway(
            request,
            execution_id=execution_id,
            gateway_url=gateway_url,
            gateway_token=gateway_token,
            timeout_seconds=timeout_seconds,
            memory_mb=memory_mb,
            input_limit_bytes=input_limit_bytes,
            output_limit_bytes=output_limit_bytes,
        )
    raise SandboxExecutionError(
        "sandbox_backend_invalid",
        f"不支持的研究沙箱后端：{backend}",
    )


def execute_in_subprocess(
    request: SandboxResearchInput,
    *,
    timeout_seconds: int,
    cpu_seconds: int,
    memory_mb: int,
    input_limit_bytes: int,
    output_limit_bytes: int,
) -> SandboxExecution:
    api_root = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory(prefix="wealthquant-sandbox-") as temp_dir:
        work_dir = Path(temp_dir)
        input_path = work_dir / "input.json"
        output_path = work_dir / "output.json"
        encoded_input = request.model_dump_json().encode("utf-8")
        if len(encoded_input) > input_limit_bytes:
            raise SandboxExecutionError(
                "sandbox_input_too_large",
                f"研究数据快照超过 {input_limit_bytes} 字节上限。",
            )
        input_path.write_bytes(encoded_input)
        input_path.chmod(0o400)

        command = [
            sys.executable,
            "-m",
            "app.sandbox.runner",
            str(input_path),
            str(output_path),
        ]
        process = subprocess.Popen(
            command,
            cwd=api_root,
            env=sandbox_environment(api_root),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            close_fds=True,
            start_new_session=True,
            preexec_fn=resource_limiter(
                cpu_seconds=cpu_seconds,
                memory_mb=memory_mb,
                output_limit_bytes=output_limit_bytes,
            ),
        )
        try:
            _stdout, stderr = process.communicate(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise SandboxExecutionError(
                "research_timeout",
                f"研究沙箱超过 {timeout_seconds} 秒执行上限，已终止。",
            ) from None

        if process.returncode == -signal.SIGXFSZ:
            raise SandboxExecutionError(
                "sandbox_output_too_large",
                f"研究沙箱输出超过 {output_limit_bytes} 字节上限。",
            )
        if process.returncode == -signal.SIGXCPU:
            raise SandboxExecutionError(
                "research_timeout",
                f"研究沙箱超过 {cpu_seconds} 秒 CPU 时间上限，已终止。",
            )
        if process.returncode != 0 or not output_path.exists():
            error_detail = (stderr or b"").decode("utf-8", errors="replace")[
                -min(output_limit_bytes, 4000) :
            ]
            raise SandboxExecutionError(
                "sandbox_process_failed",
                f"研究沙箱异常退出（code={process.returncode}）：{error_detail}",
            )
        if output_path.stat().st_size > output_limit_bytes:
            raise SandboxExecutionError(
                "sandbox_output_too_large",
                f"研究沙箱输出超过 {output_limit_bytes} 字节上限。",
            )

        output = SandboxResearchOutput.model_validate_json(output_path.read_bytes())
        if output.status == "failed":
            raise SandboxExecutionError(
                output.error_code or "research_execution_failed",
                output.error_message or "研究任务执行失败。",
            )
        if output.result is None:
            raise SandboxExecutionError(
                "sandbox_protocol_error",
                "研究沙箱未返回结果。",
            )
        return SandboxExecution(
            result=output.result,
            stdout_log=output.stdout_log,
            stderr_log=output.stderr_log,
        )


def execute_via_gateway(
    request: SandboxResearchInput,
    *,
    execution_id: str,
    gateway_url: str,
    gateway_token: str,
    timeout_seconds: int,
    memory_mb: int,
    input_limit_bytes: int,
    output_limit_bytes: int,
) -> SandboxExecution:
    gateway_request = SandboxGatewayExecutionRequest(
        execution_id=execution_id,
        request=request,
        timeout_seconds=timeout_seconds,
        memory_mb=memory_mb,
        output_limit_bytes=output_limit_bytes,
    )
    encoded_input = gateway_request.model_dump_json().encode("utf-8")
    if len(encoded_input) > input_limit_bytes:
        raise SandboxExecutionError(
            "sandbox_input_too_large",
            f"研究数据快照超过 {input_limit_bytes} 字节上限。",
        )

    endpoint = f"{gateway_url.rstrip('/')}/v1/executions"
    http_request = urllib.request.Request(
        endpoint,
        data=encoded_input,
        headers={
            "Authorization": f"Bearer {gateway_token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            http_request,
            timeout=timeout_seconds + 15,
        ) as response:
            encoded_output = response.read(output_limit_bytes + 1)
    except urllib.error.HTTPError as exc:
        detail = exc.read(4000).decode("utf-8", errors="replace")
        error_code = "sandbox_gateway_rejected"
        error_message = f"Sandbox Gateway 拒绝执行（HTTP {exc.code}）：{detail}"
        try:
            parsed_detail = json.loads(detail).get("detail", {})
            if isinstance(parsed_detail, dict):
                error_code = str(parsed_detail.get("code") or error_code)
                error_message = str(parsed_detail.get("message") or error_message)
        except (AttributeError, json.JSONDecodeError):
            pass
        raise SandboxExecutionError(
            error_code,
            error_message,
        ) from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SandboxExecutionError(
            "sandbox_gateway_unavailable",
            f"Sandbox Gateway 不可用：{exc.reason if hasattr(exc, 'reason') else exc}",
        ) from None

    if len(encoded_output) > output_limit_bytes:
        raise SandboxExecutionError(
            "sandbox_output_too_large",
            f"研究沙箱输出超过 {output_limit_bytes} 字节上限。",
        )
    try:
        gateway_response = SandboxGatewayExecutionResponse.model_validate_json(encoded_output)
    except ValidationError as exc:
        raise SandboxExecutionError(
            "sandbox_protocol_error",
            f"Sandbox Gateway 返回无效协议：{exc}",
        ) from None
    if gateway_response.execution_id != execution_id:
        raise SandboxExecutionError(
            "sandbox_protocol_error",
            "Sandbox Gateway 返回的执行标识不匹配。",
        )
    output = gateway_response.output
    if output.status == "failed":
        raise SandboxExecutionError(
            output.error_code or "research_execution_failed",
            output.error_message or "研究任务执行失败。",
        )
    if output.result is None:
        raise SandboxExecutionError(
            "sandbox_protocol_error",
            "Sandbox Gateway 未返回研究结果。",
        )
    return SandboxExecution(
        result=output.result,
        stdout_log=output.stdout_log,
        stderr_log=output.stderr_log,
    )


def cancel_gateway_execution(
    *,
    execution_id: str,
    gateway_url: str,
    gateway_token: str,
) -> None:
    endpoint = f"{gateway_url.rstrip('/')}/v1/executions/{execution_id}"
    request = urllib.request.Request(
        endpoint,
        headers={"Authorization": f"Bearer {gateway_token}"},
        method="DELETE",
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            response.read(1024)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
        raise SandboxExecutionError(
            "sandbox_gateway_cancel_failed",
            f"Sandbox Gateway 取消失败：{exc}",
        ) from None


def sandbox_environment(api_root: Path) -> dict[str, str]:
    environment = {
        "BLIS_NUM_THREADS": "1",
        "LANG": os.environ.get("LANG", "C.UTF-8"),
        "MKL_NUM_THREADS": "1",
        "NUMBA_CACHE_DIR": "/tmp/numba-cache",
        "NUMBA_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1",
        "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1",
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(api_root),
        "PYTHONUNBUFFERED": "1",
        "VECLIB_MAXIMUM_THREADS": "1",
    }
    return environment


def resource_limiter(
    *,
    cpu_seconds: int,
    memory_mb: int,
    output_limit_bytes: int,
) -> Callable[[], None] | None:
    if os.name != "posix":
        return None

    def apply_limits() -> None:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
        resource.setrlimit(
            resource.RLIMIT_FSIZE,
            (output_limit_bytes, output_limit_bytes),
        )
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        if hasattr(resource, "RLIMIT_NPROC"):
            resource.setrlimit(resource.RLIMIT_NPROC, (32, 32))
        if sys.platform.startswith("linux") and hasattr(resource, "RLIMIT_AS"):
            memory_bytes = memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))

    return apply_limits
