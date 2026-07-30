from __future__ import annotations

import json
import logging
from io import StringIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.observability import (
    DATA_PLATFORM_METRIC_NAMES,
    data_platform_metrics,
    log_data_event,
    metrics_payload,
)
from app.observability.structured_logging import SafeJsonFormatter

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_metrics_endpoint_exposes_all_fourteen_low_cardinality_metrics() -> None:
    data_platform_metrics.raw_bytes.inc(7)
    data_platform_metrics.transform_rows.labels("cn_a_daily_bars").inc(3)
    data_platform_metrics.snapshot_query_duration.labels(
        "snapshot",
        "success",
    ).observe(0.01)

    response = TestClient(create_app()).get("/metrics")
    body = response.text

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert metrics_payload()
    assert len(DATA_PLATFORM_METRIC_NAMES) == 14
    assert all(name in body for name in DATA_PLATFORM_METRIC_NAMES)
    forbidden_labels = {"run_id", "task_run_id", "user_id", "symbol", "secret"}
    assert not any(f'{label}="' in body for label in forbidden_labels)


def test_structured_data_log_is_json_and_rejects_sensitive_context() -> None:
    stream = StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(SafeJsonFormatter())
    logger = logging.getLogger("tests.data-observability")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)

    log_data_event(
        logger,
        "data_task_finished",
        component="data-worker",
        asset="cn_a_daily_bars",
        task_kind="transform",
        status="succeeded",
        partition_key_hash="sha256:bounded",
    )

    payload = json.loads(stream.getvalue())
    assert payload["event"] == "data_task_finished"
    assert payload["asset"] == "cn_a_daily_bars"
    serialized = json.dumps(payload)
    assert "run_id" not in serialized
    assert "task_run_id" not in serialized
    assert "user_id" not in serialized
    with pytest.raises(ValueError, match="安全清单"):
        log_data_event(logger, "forbidden", run_id="private")
    with pytest.raises(ValueError, match="安全清单"):
        log_data_event(logger, "forbidden", token="private")


def test_prometheus_dashboard_and_ten_alert_classes_are_wired() -> None:
    prometheus = (
        REPO_ROOT / "infra/prometheus/prometheus.yml"
    ).read_text(encoding="utf-8")
    alerts = (
        REPO_ROOT / "infra/prometheus/rules/data-platform-alerts.yml"
    ).read_text(encoding="utf-8")
    dashboard = json.loads(
        (
            REPO_ROOT / "infra/grafana/dashboards/data-platform.json"
        ).read_text(encoding="utf-8")
    )

    assert "metrics_path: /metrics" in prometheus
    assert "data-worker:9101" in prometheus
    assert "/etc/prometheus/rules/*.yml" in prometheus
    assert alerts.count("- alert:") == 10
    for alert in (
        "DataAssetFreshnessSlaBreached",
        "DataAutomationFireDelayed",
        "DataSourceAuthenticationFailure",
        "DataSourceSchemaChanged",
        "DataQualityBlocked",
        "DataOutboxStalled",
        "DataWorkerHeartbeatLost",
        "DataObjectHashMismatch",
        "DataWatermarkStalled",
        "DataReleaseConflict",
    ):
        assert f"alert: {alert}" in alerts
    expressions = " ".join(
        str(target.get("expr", ""))
        for panel in dashboard["panels"]
        for target in panel.get("targets", [])
    )
    assert dashboard["uid"] == "wealth-quant-data-platform"
    assert "data_asset_freshness_seconds" in expressions
    assert "data_source_request_total" in expressions
    assert "data_snapshot_query_duration_seconds_bucket" in expressions
