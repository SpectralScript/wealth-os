from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from verify_wealth_os_execution_boundaries import (  # noqa: E402
    EXPECTED_CATEGORIES,
    compare_surfaces,
    discover_broker_schedules_from_source,
    discover_compose_services_from_source,
    discover_external_http_writes_from_source,
    discover_mutation_routes_from_source,
    discover_surfaces,
    discover_web_mutations_from_source,
    load_manifest,
    validate,
)

from app.main import create_app  # noqa: E402

MANIFEST_PATH = REPO_ROOT / "docs/project/wealth-os-execution-boundary-allowlist.json"


def _current_boundary():
    return discover_surfaces(REPO_ROOT), load_manifest(MANIFEST_PATH)


def test_current_external_execution_surfaces_are_explicitly_classified() -> None:
    errors, actual = validate(REPO_ROOT, MANIFEST_PATH)

    assert errors == []
    assert set(actual) == EXPECTED_CATEGORIES
    assert actual["broker_sdk_imports"] == set()


def test_t05_runtime_has_no_live_broker_entrypoint_or_scheduler() -> None:
    actual, _ = _current_boundary()

    assert actual["broker_schedules"] == set()
    assert actual["compose_services"] == set()
    assert actual["public_broker_settings"] == set()
    assert "apps/api/app/main.py:brokers_router" not in actual["api_route_mounts"]
    assert not any("broker-submissions" in route for route in actual["api_mutation_routes"])
    assert not any("post_rebalance_convert" in route for route in actual["api_mutation_routes"])


def test_t05_openapi_does_not_publish_live_broker_mutations() -> None:
    paths = create_app().openapi()["paths"]

    assert not any(path.startswith("/api/v1/brokers") for path in paths)
    assert not any("broker-submissions" in path for path in paths)
    assert "/api/v1/rebalance/proposals/{proposal_id}/convert" not in paths


@pytest.mark.parametrize(
    ("category", "surface"),
    [
        ("api_route_mounts", "apps/api/app/main.py:new_live_router"),
        (
            "api_mutation_routes",
            "apps/api/app/api/v1/live.py:POST:/orders:submit_live_order",
        ),
        (
            "external_http_writes",
            "apps/api/app/connectors/new.py:Client.submit:POST:'/orders'",
        ),
        (
            "broker_adapter_implementations",
            "apps/api/app/orders/live.py:LiveAdapter.submit_order",
        ),
        (
            "broker_adapter_calls",
            "apps/api/app/services/live.py:submit:adapter.submit_order",
        ),
        (
            "default_broker_adapter",
            "apps/api/app/services/orders.py:adapter=LiveBrokerAdapter",
        ),
        (
            "broker_schedules",
            "apps/api/app/workers/live.py:wealth_quant.broker.submit_orders",
        ),
        ("compose_services", "compose.yml:live-order-worker:profile=DEFAULT"),
        (
            "public_broker_settings",
            "apps/api/app/core/config.py:broker_live_order_endpoint",
        ),
        (
            "web_mutation_clients",
            "apps/web/src/lib/api/live.ts:submitLiveOrder",
        ),
        (
            "web_navigation",
            "apps/web/src/components/layout/main-navigation.ts:/trading/live",
        ),
        ("broker_sdk_imports", "apps/api/app/connectors/live.py:ib_insync"),
    ],
)
def test_controlled_new_surface_is_rejected(category: str, surface: str) -> None:
    actual, manifest = _current_boundary()
    injected = {name: set(items) for name, items in actual.items()}
    injected[category].add(surface)

    errors = compare_surfaces(injected, manifest)

    assert any("禁止新增或重新启用" in error and surface in error for error in errors)


def test_t07_physically_removes_legacy_execution_implementations() -> None:
    removed_paths = (
        "apps/api/app/connectors/ibkr_agent.py",
        "apps/api/app/connectors/ibkr_client_portal.py",
        "apps/api/app/connectors/qmt_agent.py",
        "apps/api/app/connectors/ptrade_agent.py",
        "apps/api/app/orders/fx_connector.py",
        "apps/api/app/orders/paper.py",
        "apps/api/app/workers/broker_celery_app.py",
        "apps/api/app/workers/broker_tasks.py",
    )

    assert all(not (REPO_ROOT / relative).exists() for relative in removed_paths)


def test_removing_allowed_offline_fact_requires_design_update() -> None:
    actual, manifest = _current_boundary()
    reduced = {name: set(items) for name, items in actual.items()}
    surface = "apps/api/app/main.py:broker_statement_imports_router"
    reduced["api_route_mounts"].remove(surface)

    errors = compare_surfaces(reduced, manifest)

    assert any("必须先更新迁移设计" in error and surface in error for error in errors)


def test_semantic_scanners_detect_controlled_source_injections() -> None:
    route_source = """
@router.post("/live/orders")
def submit_live_order() -> None:
    pass
"""
    http_source = """
class LiveConnector:
    def submit(self) -> None:
        self.client.post("/orders")
        self.client.request("DELETE", "/orders/1")
"""
    schedule_source = """
TASK_NAME = "wealth_quant.broker.submit_orders"
"""
    web_source = """
export function submitLiveOrder(payload: unknown) {
  return postJson<unknown>("/live/orders", { body: payload });
}
"""

    assert discover_mutation_routes_from_source("api/v1/live.py", route_source) == {
        "api/v1/live.py:POST:/live/orders:submit_live_order"
    }
    assert discover_external_http_writes_from_source("connectors/live.py", http_source) == {
        "connectors/live.py:LiveConnector.submit:DELETE:'/orders/1'",
        "connectors/live.py:LiveConnector.submit:POST:'/orders'",
    }
    assert discover_broker_schedules_from_source("workers/live.py", schedule_source) == {
        "workers/live.py:wealth_quant.broker.submit_orders"
    }
    assert discover_web_mutations_from_source("lib/api/live.ts", web_source) == {
        "lib/api/live.ts:submitLiveOrder"
    }


def test_compose_scanner_distinguishes_default_and_profiled_services() -> None:
    source = """
services:
  live-order-worker:
    command: wealth_quant.broker.worker
  connector:
    command: ibkr_agent
    profiles: ["ibkr"]
"""

    assert discover_compose_services_from_source("compose.yml", source) == {
        "compose.yml:connector:profile=ibkr",
        "compose.yml:live-order-worker:profile=DEFAULT",
    }
