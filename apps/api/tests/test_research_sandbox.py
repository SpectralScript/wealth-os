from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.jobs.types import JobType
from app.sandbox.executor import (
    SandboxExecutionError,
    execute_in_subprocess,
    execute_via_gateway,
    sandbox_environment,
)
from app.sandbox.gateway import (
    GatewayExecutionError,
    GatewaySettings,
    app,
    build_container_command,
    container_image_for_request,
)
from app.sandbox.protocol import (
    SandboxGatewayExecutionRequest,
    SandboxResearchInput,
)
from app.sandbox.runner import BoundedTextBuffer, run_sandbox_request


def test_sandbox_environment_does_not_forward_application_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secrets = {
        "DATABASE_URL": "postgresql://secret",
        "REDIS_URL": "redis://secret",
        "JWT_SECRET_KEY": "jwt-secret",
        "TUSHARE_TOKEN": "data-secret",
        "BROKER_API_KEY": "broker-secret",
    }
    for key, value in secrets.items():
        monkeypatch.setenv(key, value)

    environment = sandbox_environment(Path("/tmp/api"))

    assert set(environment) == {
        "BLIS_NUM_THREADS",
        "LANG",
        "MKL_NUM_THREADS",
        "NUMBA_CACHE_DIR",
        "NUMBA_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "PATH",
        "PYTHONDONTWRITEBYTECODE",
        "PYTHONPATH",
        "PYTHONUNBUFFERED",
        "VECLIB_MAXIMUM_THREADS",
    }
    assert environment["NUMBA_CACHE_DIR"] == "/tmp/numba-cache"
    assert {
        environment[key]
        for key in (
            "BLIS_NUM_THREADS",
            "MKL_NUM_THREADS",
            "NUMBA_NUM_THREADS",
            "NUMEXPR_NUM_THREADS",
            "OMP_NUM_THREADS",
            "OPENBLAS_NUM_THREADS",
            "VECLIB_MAXIMUM_THREADS",
        )
    } == {"1"}
    assert not set(secrets) & set(environment)


def test_sandbox_log_buffer_is_bounded_and_marks_truncation() -> None:
    buffer = BoundedTextBuffer(limit=5)

    assert buffer.write("123456789") == 9
    buffer.flush()

    assert buffer.getvalue() == "12345\n[日志已截断，最多保留 5 个字符]\n"


def test_sandbox_captures_strategy_standard_output() -> None:
    request = SandboxResearchInput(
        job_type=JobType.PYTHON_BACKTEST,
        payload={
            "name": "沙箱日志验证",
            "code": (
                "def initialize(context):\n"
                "    print('策略日志已捕获')\n"
                "    raise ValueError('停止验证')"
            ),
            "market": "CN",
            "symbols": ["600000.SS"],
            "start_date": "2026-05-11",
            "end_date": "2026-05-12",
            "initial_cash": "2000.00",
            "data_items": [],
        },
        bars_by_symbol={"600000.SS": []},
        data_item_records={},
        data_dependencies=[],
    )

    output = run_sandbox_request(request)

    assert output.status == "failed"
    assert output.stdout_log == "策略日志已捕获\n"
    assert output.stderr_log == ""


def test_sandbox_terminates_strategy_after_wall_clock_timeout() -> None:
    request = SandboxResearchInput(
        job_type=JobType.PYTHON_BACKTEST,
        payload={
            "name": "沙箱超时验证",
            "code": "while True:\n    pass",
            "market": "CN",
            "symbols": ["600000.SS"],
            "start_date": "2026-05-11",
            "end_date": "2026-05-12",
            "initial_cash": "2000.00",
            "data_items": [],
        },
        bars_by_symbol={"600000.SS": []},
        data_item_records={},
        data_dependencies=[],
    )

    with pytest.raises(SandboxExecutionError) as error:
        execute_in_subprocess(
            request,
            timeout_seconds=1,
            cpu_seconds=10,
            memory_mb=512,
            input_limit_bytes=1024 * 1024,
            output_limit_bytes=1024 * 1024,
        )

    assert error.value.code == "research_timeout"


def test_gateway_rejects_unauthenticated_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SANDBOX_GATEWAY_TOKEN", "a" * 32)
    monkeypatch.setenv("SANDBOX_CONTAINER_IMAGE", "wealth-quant-api:test")
    client = TestClient(app)

    response = client.post("/v1/executions", json={})

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "sandbox_gateway_unauthorized"


def test_container_command_enforces_strong_isolation() -> None:
    settings = GatewaySettings(
        token="a" * 32,
        image="wealth-quant-api:test",
        qlib_image="wealth-quant-qlib:test",
        docker_binary="docker",
        max_timeout_seconds=120,
        max_memory_mb=1024,
        max_output_bytes=16 * 1024 * 1024,
        cpus=1,
        pids_limit=64,
    )

    command = build_container_command(
        settings=settings,
        container_name="wealthquant-sandbox-job_12345678",
        timeout_seconds=120,
        memory_mb=512,
        output_limit_bytes=1024 * 1024,
    )

    assert "--network=none" in command
    assert "--interactive" in command
    assert "--read-only" in command
    assert "--cap-drop=ALL" in command
    assert "--security-opt=no-new-privileges:true" in command
    assert "--memory=512m" in command
    assert "--memory-swap=512m" in command
    assert "--pids-limit=64" in command
    assert "--user=10001:10001" in command
    assert "--env=NUMBA_CACHE_DIR=/tmp/numba-cache" in command
    assert "--env=OPENBLAS_NUM_THREADS=1" in command
    assert "--env=NUMBA_NUM_THREADS=1" in command
    assert not any("DATABASE_URL" in part for part in command)
    assert not any("docker.sock" in part for part in command)


def test_gateway_routes_qlib_workflow_to_dedicated_image() -> None:
    settings = GatewaySettings(
        token="a" * 32,
        image="wealth-quant-api:test",
        qlib_image="wealth-quant-qlib:test",
        docker_binary="docker",
        max_timeout_seconds=120,
        max_memory_mb=1024,
        max_output_bytes=16 * 1024 * 1024,
        cpus=1,
        pids_limit=64,
    )
    request = SandboxResearchInput(
        job_type=JobType.QLIB_WORKFLOW,
        payload={},
        bars_by_symbol={},
        data_item_records={},
        data_dependencies=[],
    )

    gateway_request = SandboxGatewayExecutionRequest(
        execution_id="qlib_job_12345678",
        request=request,
        timeout_seconds=120,
        memory_mb=512,
        output_limit_bytes=1024 * 1024,
    )

    selected = container_image_for_request(gateway_request, settings=settings)

    assert selected == "wealth-quant-qlib:test"
    with pytest.raises(
        GatewayExecutionError,
        match="尚未配置 Qlib",
    ):
        container_image_for_request(
            gateway_request,
            settings=GatewaySettings(
                token=settings.token,
                image=settings.image,
                qlib_image=None,
                docker_binary=settings.docker_binary,
                max_timeout_seconds=settings.max_timeout_seconds,
                max_memory_mb=settings.max_memory_mb,
                max_output_bytes=settings.max_output_bytes,
                cpus=settings.cpus,
                pids_limit=settings.pids_limit,
            ),
        )


def test_gateway_executor_validates_execution_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = SandboxResearchInput(
        job_type=JobType.PYTHON_BACKTEST,
        payload={
            "name": "Gateway 协议验证",
            "code": "def initialize(context):\n    pass",
            "market": "CN",
            "symbols": ["600000.SS"],
            "start_date": "2026-05-11",
            "end_date": "2026-05-12",
            "initial_cash": "2000.00",
            "data_items": [],
        },
        bars_by_symbol={"600000.SS": []},
        data_item_records={},
        data_dependencies=[],
    )

    class FakeResponse:
        def __enter__(self) -> "FakeResponse":
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def read(self, _limit: int) -> bytes:
            return (
                b'{"execution_id":"other_job","output":{"status":"succeeded","result":{"ok":true}}}'
            )

    monkeypatch.setattr(
        "app.sandbox.executor.urllib.request.urlopen",
        lambda *_args, **_kwargs: FakeResponse(),
    )

    with pytest.raises(SandboxExecutionError) as error:
        execute_via_gateway(
            request,
            execution_id="job_12345678",
            gateway_url="http://sandbox-gateway:8090",
            gateway_token="a" * 32,
            timeout_seconds=120,
            memory_mb=512,
            input_limit_bytes=1024 * 1024,
            output_limit_bytes=1024 * 1024,
        )

    assert error.value.code == "sandbox_protocol_error"
