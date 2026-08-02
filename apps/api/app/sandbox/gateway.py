from __future__ import annotations

import hmac
import os
import re
import signal
import subprocess
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, FastAPI, Header, HTTPException, status

from app.api.error_handlers import register_api_error_handlers
from app.sandbox.protocol import (
    SandboxGatewayExecutionRequest,
    SandboxGatewayExecutionResponse,
    SandboxResearchOutput,
)

EXECUTION_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")
execution_slot = threading.BoundedSemaphore(
    value=max(1, int(os.environ.get("SANDBOX_GATEWAY_CONCURRENCY", "1")))
)


@dataclass(frozen=True)
class GatewaySettings:
    token: str
    image: str
    qlib_image: str | None
    docker_binary: str
    max_timeout_seconds: int
    max_memory_mb: int
    max_output_bytes: int
    cpus: float
    pids_limit: int

    @classmethod
    def from_environment(cls) -> GatewaySettings:
        token = os.environ.get("SANDBOX_GATEWAY_TOKEN", "")
        image = os.environ.get("SANDBOX_CONTAINER_IMAGE", "")
        if len(token) < 32:
            raise RuntimeError("SANDBOX_GATEWAY_TOKEN 长度必须至少为 32 个字符。")
        if not image:
            raise RuntimeError("SANDBOX_CONTAINER_IMAGE 不能为空。")
        return cls(
            token=token,
            image=image,
            qlib_image=(os.environ.get("SANDBOX_QLIB_CONTAINER_IMAGE") or None),
            docker_binary=os.environ.get("SANDBOX_DOCKER_BINARY", "docker"),
            max_timeout_seconds=int(os.environ.get("SANDBOX_GATEWAY_MAX_TIMEOUT_SECONDS", "900")),
            max_memory_mb=int(os.environ.get("SANDBOX_GATEWAY_MAX_MEMORY_MB", "4096")),
            max_output_bytes=int(
                os.environ.get(
                    "SANDBOX_GATEWAY_MAX_OUTPUT_BYTES",
                    str(64 * 1024 * 1024),
                )
            ),
            cpus=float(os.environ.get("SANDBOX_CONTAINER_CPUS", "1")),
            pids_limit=int(os.environ.get("SANDBOX_CONTAINER_PIDS_LIMIT", "64")),
        )


class GatewayExecutionError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int) -> None:
        super().__init__(message)
        self.code = code
        self.http_status = http_status


app = FastAPI(
    title="WealthQuant Sandbox Gateway",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
register_api_error_handlers(app)


def require_gateway_token(authorization: str | None = Header(default=None)) -> None:
    settings = GatewaySettings.from_environment()
    expected = f"Bearer {settings.token}"
    if authorization is None or not hmac.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "sandbox_gateway_unauthorized", "message": "认证失败。"},
        )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    settings = GatewaySettings.from_environment()
    try:
        result = subprocess.run(
            [
                settings.docker_binary,
                "version",
                "--format",
                "{{.Server.Version}}",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result is None or result.returncode != 0:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "docker_unavailable", "message": "容器运行时不可用。"},
        )
    return {"status": "ready"}


@app.post(
    "/v1/executions",
    response_model=SandboxGatewayExecutionResponse,
    dependencies=[Depends(require_gateway_token)],
)
def execute(
    payload: SandboxGatewayExecutionRequest,
) -> SandboxGatewayExecutionResponse:
    if not execution_slot.acquire(blocking=False):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "sandbox_gateway_busy",
                "message": "研究沙箱已满载，请稍后重试。",
            },
        )
    try:
        settings = GatewaySettings.from_environment()
        output = execute_in_container(payload, settings=settings)
        return SandboxGatewayExecutionResponse(
            execution_id=payload.execution_id,
            output=output,
        )
    except GatewayExecutionError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from None
    finally:
        execution_slot.release()


@app.delete(
    "/v1/executions/{execution_id}",
    dependencies=[Depends(require_gateway_token)],
)
def cancel(
    execution_id: str,
) -> dict[str, str]:
    settings = GatewaySettings.from_environment()
    container_name = container_name_for(execution_id)
    remove_container(settings, container_name)
    return {"execution_id": execution_id, "status": "cancelled"}


def execute_in_container(
    payload: SandboxGatewayExecutionRequest,
    *,
    settings: GatewaySettings,
) -> SandboxResearchOutput:
    timeout_seconds = min(payload.timeout_seconds, settings.max_timeout_seconds)
    memory_mb = min(payload.memory_mb, settings.max_memory_mb)
    output_limit_bytes = min(
        payload.output_limit_bytes,
        settings.max_output_bytes,
    )
    container_name = container_name_for(payload.execution_id)
    encoded_input = payload.request.model_dump_json().encode("utf-8")
    command = build_container_command(
        settings=settings,
        container_name=container_name,
        timeout_seconds=timeout_seconds,
        memory_mb=memory_mb,
        output_limit_bytes=output_limit_bytes,
        image=container_image_for_request(payload, settings=settings),
    )
    remove_container(settings, container_name)

    with tempfile.TemporaryFile() as stdout_file, tempfile.TemporaryFile() as stderr_file:
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=stdout_file,
                stderr=stderr_file,
                close_fds=True,
                start_new_session=True,
                preexec_fn=gateway_process_limiter(output_limit_bytes),
            )
        except OSError as exc:
            raise GatewayExecutionError(
                "docker_unavailable",
                f"无法启动容器运行时：{exc}",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None

        try:
            process.communicate(input=encoded_input, timeout=timeout_seconds + 5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            remove_container(settings, container_name)
            raise GatewayExecutionError(
                "research_timeout",
                f"研究容器超过 {timeout_seconds} 秒执行上限，已终止。",
                status.HTTP_504_GATEWAY_TIMEOUT,
            ) from None
        finally:
            if process.poll() is not None and process.returncode != 0:
                remove_container(settings, container_name)

        stdout_file.seek(0)
        encoded_output = stdout_file.read(output_limit_bytes + 1)
        if len(encoded_output) > output_limit_bytes:
            raise GatewayExecutionError(
                "sandbox_output_too_large",
                f"研究容器输出超过 {output_limit_bytes} 字节上限。",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if process.returncode == -signal.SIGXFSZ:
            raise GatewayExecutionError(
                "sandbox_output_too_large",
                f"研究容器输出超过 {output_limit_bytes} 字节上限。",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if process.returncode != 0:
            stderr_file.seek(0)
            detail = stderr_file.read(4000).decode("utf-8", errors="replace")
            raise GatewayExecutionError(
                "sandbox_container_failed",
                f"研究容器异常退出（code={process.returncode}）：{detail}",
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    try:
        return SandboxResearchOutput.model_validate_json(encoded_output)
    except Exception as exc:
        raise GatewayExecutionError(
            "sandbox_protocol_error",
            f"研究容器返回无效协议：{exc}",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from None


def build_container_command(
    *,
    settings: GatewaySettings,
    container_name: str,
    timeout_seconds: int,
    memory_mb: int,
    output_limit_bytes: int,
    image: str | None = None,
) -> list[str]:
    del timeout_seconds
    return [
        settings.docker_binary,
        "run",
        "--rm",
        "--interactive",
        "--pull=never",
        f"--name={container_name}",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        f"--cpus={settings.cpus}",
        f"--memory={memory_mb}m",
        f"--memory-swap={memory_mb}m",
        f"--pids-limit={settings.pids_limit}",
        "--ulimit=nofile=64:64",
        f"--ulimit=fsize={output_limit_bytes}:{output_limit_bytes}",
        "--tmpfs=/tmp:rw,noexec,nosuid,size=64m",
        "--user=10001:10001",
        "--workdir=/app/apps/api",
        "--env=BLIS_NUM_THREADS=1",
        "--env=LANG=C.UTF-8",
        "--env=MKL_NUM_THREADS=1",
        "--env=NUMBA_CACHE_DIR=/tmp/numba-cache",
        "--env=NUMBA_NUM_THREADS=1",
        "--env=NUMEXPR_NUM_THREADS=1",
        "--env=OMP_NUM_THREADS=1",
        "--env=OPENBLAS_NUM_THREADS=1",
        "--env=PYTHONDONTWRITEBYTECODE=1",
        "--env=PYTHONUNBUFFERED=1",
        "--env=VECLIB_MAXIMUM_THREADS=1",
        image or settings.image,
        "/app/apps/api/.venv/bin/python",
        "-m",
        "app.sandbox.runner",
        "-",
        "-",
    ]


def container_image_for_request(
    payload: SandboxGatewayExecutionRequest,
    *,
    settings: GatewaySettings,
) -> str:
    if payload.request.job_type.value != "qlib_workflow":
        return settings.image
    if settings.qlib_image is None:
        raise GatewayExecutionError(
            "qlib_runtime_not_configured",
            "Sandbox Gateway 尚未配置 Qlib 0.9.7 专用研究镜像。",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return settings.qlib_image


def container_name_for(execution_id: str) -> str:
    if not EXECUTION_ID_PATTERN.fullmatch(execution_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "invalid_execution_id", "message": "执行标识无效。"},
        )
    return f"wealthquant-sandbox-{execution_id}"


def remove_container(settings: GatewaySettings, container_name: str) -> None:
    try:
        subprocess.run(
            [settings.docker_binary, "rm", "--force", container_name],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return


def gateway_process_limiter(output_limit_bytes: int) -> Callable[[], None] | None:
    if os.name != "posix":
        return None

    def apply_limits() -> None:
        import resource

        resource.setrlimit(
            resource.RLIMIT_FSIZE,
            (output_limit_bytes, output_limit_bytes),
        )
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))

    return apply_limits
