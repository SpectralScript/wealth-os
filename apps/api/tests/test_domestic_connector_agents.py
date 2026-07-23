import ast
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.connectors.domestic_agent import (
    DomesticConnectorError,
    DomesticConnectorSettings,
    DomesticProviderHealth,
    DomesticSnapshotResult,
    create_domestic_connector_app,
)
from app.schemas.broker import (
    BrokerAccountSnapshotCreate,
    BrokerSnapshotCoverage,
)

TOKEN = "domestic-connector-token-at-least-32-characters"
ACCOUNT_ID = "account-600000"
FULL_COVERAGE = BrokerSnapshotCoverage(
    cash=True,
    positions=True,
    orders=True,
    executions=True,
)


class FixtureProvider:
    def __init__(
        self,
        *,
        provider_code: Literal["qmt", "ptrade"] = "qmt",
        health_coverage: BrokerSnapshotCoverage = FULL_COVERAGE,
        snapshot_coverage: BrokerSnapshotCoverage = FULL_COVERAGE,
        result_coverage: BrokerSnapshotCoverage = FULL_COVERAGE,
        logged_in: bool = True,
        result_account_id: str = ACCOUNT_ID,
    ) -> None:
        self.provider_code = provider_code
        self.health_coverage = health_coverage
        self.snapshot_coverage = snapshot_coverage
        self.result_coverage = result_coverage
        self.logged_in = logged_in
        self.result_account_id = result_account_id

    def health(self) -> DomesticProviderHealth:
        return DomesticProviderHealth(
            provider_code=self.provider_code,
            sdk_loaded=True,
            logged_in=self.logged_in,
            available_accounts=[ACCOUNT_ID],
            verified_coverage=self.health_coverage,
            detail="fixture",
        )

    def get_snapshot(self, external_account_id: str) -> DomesticSnapshotResult:
        del external_account_id
        as_of = datetime(2026, 7, 23, 15, 1, tzinfo=ZoneInfo("Asia/Shanghai"))
        return DomesticSnapshotResult(
            external_account_id=self.result_account_id,
            snapshot=BrokerAccountSnapshotCreate(
                as_of=as_of,
                cash_balance=Decimal("100000"),
                available_cash=Decimal("88000"),
                currency="CNY",
                execution_window_start=as_of.replace(hour=9, minute=15),
                coverage=self.snapshot_coverage,
                raw_payload={"provider_snapshot_id": "snapshot-1"},
            ),
            verified_coverage=self.result_coverage,
        )


def connector_client(provider: FixtureProvider) -> TestClient:
    settings = DomesticConnectorSettings(
        provider_code="qmt",
        internal_token=SecretStr(TOKEN),
        allowed_accounts=frozenset({ACCOUNT_ID}),
    )
    app = create_domestic_connector_app(
        provider_code="qmt",
        settings_factory=lambda: settings,
        provider_factory=lambda: provider,
    )
    return TestClient(app)


def test_qmt_agent_returns_only_verified_standard_snapshot() -> None:
    with connector_client(FixtureProvider()) as client:
        health = client.get("/health")
        snapshot = client.get(
            f"/v1/accounts/{ACCOUNT_ID}/snapshot",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )

    assert health.status_code == 200
    assert health.json()["provider_code"] == "qmt"
    assert health.json()["allowed_account_count"] == 1
    assert ACCOUNT_ID not in health.text
    assert health.json()["verified_coverage"]["executions"] is True
    assert snapshot.status_code == 200
    assert snapshot.json()["cash_balance"] == "100000"
    assert snapshot.json()["coverage"] == {
        "cash": True,
        "positions": True,
        "orders": True,
        "executions": True,
    }
    assert TOKEN not in snapshot.text


def test_agent_rejects_invalid_token_and_unlisted_account() -> None:
    with connector_client(FixtureProvider()) as client:
        unauthenticated = client.get(f"/v1/accounts/{ACCOUNT_ID}/snapshot")
        unlisted = client.get(
            "/v1/accounts/another-account/snapshot",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )

    assert unauthenticated.status_code == 401
    assert unlisted.status_code == 403


def test_agent_health_fails_closed_when_sdk_is_not_logged_in() -> None:
    with connector_client(FixtureProvider(logged_in=False)) as client:
        health = client.get("/health")
        snapshot = client.get(
            f"/v1/accounts/{ACCOUNT_ID}/snapshot",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )

    assert health.status_code == 503
    assert snapshot.status_code == 502


def test_agent_rejects_unverified_coverage_and_account_mismatch() -> None:
    partial = BrokerSnapshotCoverage(
        cash=True,
        positions=True,
        orders=False,
        executions=False,
    )
    with connector_client(FixtureProvider(health_coverage=partial)) as client:
        unverified = client.get(
            f"/v1/accounts/{ACCOUNT_ID}/snapshot",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )
    with connector_client(FixtureProvider(result_account_id="another-account")) as client:
        mismatch = client.get(
            f"/v1/accounts/{ACCOUNT_ID}/snapshot",
            headers={"Authorization": f"Bearer {TOKEN}"},
        )

    assert unverified.status_code == 502
    assert "未证明 orders" in unverified.json()["detail"]
    assert mismatch.status_code == 502
    assert "账户身份" in mismatch.json()["detail"]


def test_agent_configuration_rejects_core_secrets_and_empty_allowlist() -> None:
    with pytest.raises(DomesticConnectorError, match="禁止注入"):
        DomesticConnectorSettings.from_env(
            "ptrade",
            environ={
                "PTRADE_CONNECTOR_INTERNAL_TOKEN": TOKEN,
                "PTRADE_CONNECTOR_ALLOWED_ACCOUNTS": ACCOUNT_ID,
                "DATABASE_URL": "postgresql://should-not-be-here",
            },
        )
    with pytest.raises(DomesticConnectorError, match="账户白名单"):
        DomesticConnectorSettings.from_env(
            "ptrade",
            environ={"PTRADE_CONNECTOR_INTERNAL_TOKEN": TOKEN},
        )


def test_domestic_connector_agents_do_not_import_core_state_or_research_modules() -> None:
    connector_root = Path(__file__).parents[1] / "app" / "connectors"
    forbidden_prefixes = (
        "app.db",
        "app.models",
        "app.services",
        "app.research",
        "app.workers",
    )
    for filename in ("domestic_agent.py", "qmt_agent.py", "ptrade_agent.py"):
        tree = ast.parse((connector_root / filename).read_text())
        imported_modules = [
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        ]
        imported_modules.extend(
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        )
        assert not any(
            module.startswith(forbidden_prefixes) for module in imported_modules
        ), f"{filename} 导入了核心状态或研究模块：{imported_modules}"
