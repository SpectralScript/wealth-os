from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import cast

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.quant_authority import build_quant_authority_report
from app.application.quant_gateway import (
    QuantCompatibilityReport,
    QuantGateway,
    QuantRiskRequest,
    QuantRiskResult,
)
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.infrastructure.wealth_quant.dependencies import get_quant_gateway
from app.main import app
from app.workers.dispatcher import JobDispatcher, get_job_dispatcher

EVIDENCE_HASH = "sha256:" + "8" * 64


class _Gateway:
    risk_calls = 0

    def compatibility(self) -> QuantCompatibilityReport:
        return QuantCompatibilityReport(
            package_version="0.1.0a3",
            public_api_version="wealth-quant.public/v1",
            capabilities=(
                "runtime.facade",
                "data.l1_l4",
                "experiment.local",
                "models.ridge",
                "research.qlib_native",
                "backtest.event",
                "backtest.vectorbt_screen",
                "risk.covariance",
                "risk.factor",
                "portfolio.cvxpy",
            ),
            schema_versions={},
            optional_dependencies={"qlib": True, "vectorbt": True, "cvxpy": True},
            compatible=True,
            missing_capabilities=(),
            broker_write_capability=False,
            automatic_model_adoption=False,
        )

    def calculate_risk(self, request: QuantRiskRequest) -> QuantRiskResult:
        self.risk_calls += 1
        assert request.weights == {"asset-a": 1.0}
        return QuantRiskResult(
            daily_variance=0.01,
            annualized_volatility=0.2,
            daily_var_95=0.1,
            daily_expected_shortfall_95=0.12,
            concentration_hhi=1.0,
            variance_contributions={"asset-a": 0.01},
        )


class _Dispatcher:
    def dispatch(self, job_id, job_type):  # type: ignore[no-untyped-def]
        return f"task-{job_id}-{job_type.value}"

    def cancel(self, task_id):  # type: ignore[no-untyped-def]
        return None


def _settings(**overrides: object) -> Settings:
    values = {
        "APP_ENV": "development",
        "wealth_quant_qlib_provider_uri": "/tmp/qlib-provider",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


@contextmanager
def _api_client(
    monkeypatch: pytest.MonkeyPatch,
    gateway: _Gateway,
) -> Generator[TestClient, None, None]:
    for key, value in {
        "APP_ENV": "development",
        "WEALTH_QUANT_QLIB_PROVIDER_URI": "/tmp/qlib-provider",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    ).execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_db() -> Generator[Session, None, None]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_quant_gateway] = lambda: cast(QuantGateway, gateway)
    app.dependency_overrides[get_job_dispatcher] = lambda: cast(JobDispatcher, _Dispatcher())
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        get_settings.cache_clear()


def _register(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "m6-8@example.com",
            "password": "SecurePass123!",
            "display_name": "M6.8",
        },
    )
    assert response.status_code == 201
    token = cast(str, response.json()["access_token"])
    return {"Authorization": f"Bearer {token}"}


def test_deployment_authority_requires_admission_evidence() -> None:
    with pytest.raises(ValidationError, match="生产只读盘点"):
        _settings(APP_ENV="production")

    settings = _settings(
        APP_ENV="production",
        wealth_quant_production_inventory_status="COMPLETE",
        wealth_quant_cutover_authorized=True,
        wealth_quant_cutover_approval_reference="change-42",
        wealth_quant_cutover_evidence_hash=EVIDENCE_HASH,
    )
    assert settings.environment == "production"


def test_authority_report_selects_only_wealth_quant() -> None:
    settings = _settings()
    report = build_quant_authority_report(
        settings,
        cast(QuantGateway, _Gateway()),
    )

    assert report.authority == "wealth_quant"
    assert all(item.ready for item in report.capabilities)
    assert {item.selected_backend for item in report.capabilities} == {"wealth_quant"}
    assert "订单和券商写入" in report.excluded_platform_responsibilities[-1]


def test_authoritative_risk_and_native_job_submission_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gateway = _Gateway()
    with _api_client(monkeypatch, gateway) as client:
        headers = _register(client)
        authority = client.get("/api/v1/quant/authority", headers=headers)
        risk = client.post(
            "/api/v1/quant/risk/covariance",
            headers=headers,
            json={
                "covariance": {"asset-a": {"asset-a": 0.01}},
                "weights": {"asset-a": 1.0},
            },
        )
        job = client.post(
            "/api/v1/quant/jobs",
            headers={**headers, "Idempotency-Key": "m6-8-build"},
            json={
                "job_type": "quant_data_build",
                "payload": {"snapshot_write": {"snapshot_id": "m6-8"}},
            },
        )
        retired_backtest = client.post(
            "/api/v1/backtests",
            headers=headers,
            json={
                "strategy_code": "legacy-ma",
                "market": "CN",
                "symbols": ["600000.SH"],
                "start_date": "2026-01-01",
                "end_date": "2026-01-31",
                "initial_cash": "100000",
            },
        )

    assert authority.status_code == 200
    assert authority.json()["authority"] == "wealth_quant"
    assert all(item["ready"] for item in authority.json()["capabilities"])
    assert risk.status_code == 200
    assert risk.json()["annualized_volatility"] == 0.2
    assert gateway.risk_calls == 1
    assert job.status_code == 202
    assert job.json()["job_type"] == "quant_data_build"
    assert job.headers["location"].endswith(f"/jobs/{job.json()['id']}")
    assert retired_backtest.status_code == 404
