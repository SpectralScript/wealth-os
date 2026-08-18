from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.jobs.types import JobType
from app.main import create_app
from app.workers.dispatcher import CeleryJobDispatcher

API_APP_ROOT = Path(__file__).resolve().parents[1] / "app"
LEGACY_ENDPOINTS = (
    "/api/v1/backtests/python/runs",
    "/api/v1/backtests/python/parameter-scans",
    "/api/v1/backtests/python/vectorized-scans",
    "/api/v1/backtests/python/strategy-validations",
)


def test_old_python_research_routes_are_not_registered() -> None:
    client = TestClient(create_app())

    for endpoint in LEGACY_ENDPOINTS:
        response = client.post(endpoint, json={})
        assert response.status_code == 404


@pytest.mark.parametrize(
    "job_type",
    (
        JobType.PYTHON_BACKTEST,
        JobType.PYTHON_PARAMETER_SCAN,
        JobType.PYTHON_VECTORIZED_SCAN,
        JobType.PYTHON_STRATEGY_VALIDATION,
    ),
)
def test_dispatcher_rejects_historical_python_job_types(job_type: JobType) -> None:
    with pytest.raises(ValueError, match="暂不支持任务类型"):
        CeleryJobDispatcher().dispatch("legacy-job", job_type)


def test_old_python_runtime_sources_are_absent() -> None:
    retired = (
        "api/sandbox_gateway.py",
        "backtesting/python_runner.py",
        "backtesting/vectorized_scan.py",
        "backtesting/strategy_validation.py",
        "sandbox/executor.py",
        "sandbox/protocol.py",
        "sandbox/runner.py",
        "services/research_jobs.py",
        "services/research_runs.py",
        "workers/research_tasks.py",
    )

    assert [relative for relative in retired if (API_APP_ROOT / relative).exists()] == []
