from __future__ import annotations

from datetime import UTC, datetime

from app.main import create_app
from app.schemas.quant_runtime import QuantDataSnapshotRead
from app.workers.data_celery_app import build_data_beat_schedule


def test_legacy_wos_data_fact_routes_are_absent_and_quant_routes_are_authoritative() -> None:
    paths = set(create_app().openapi()["paths"])

    assert "/api/v1/data/standard-items/{item_code}/read" not in paths
    assert "/api/v1/data/standard-items/{item_code}/partitions" not in paths
    assert "/api/v1/quant/data/snapshots" in paths
    assert "/api/v1/quant/data/read" in paths
    assert "/api/v1/quant/jobs" in paths
    assert "/api/v1/data/standard-items/{item_code}/live" in paths
    assert "/api/v1/data/sources" in paths


def test_data_worker_only_schedules_platform_source_health() -> None:
    schedule = build_data_beat_schedule(queue="data")

    assert schedule == {
        "check-data-platform-source-health": {
            "task": "wealth_quant.data_platform.check_source_health",
            "schedule": schedule["check-data-platform-source-health"]["schedule"],
            "options": {"queue": "data"},
        }
    }


def test_quant_snapshot_projection_exposes_bounded_partition_and_lineage_facts() -> None:
    instant = datetime(2026, 8, 1, tzinfo=UTC)
    value = QuantDataSnapshotRead.model_validate(
        {
            "identity": {
                "snapshot_id": "m6_12_l2_v1",
                "asset_key": "cn_a_daily_bars",
                "layer": "standard",
                "contract_version": 1,
                "contract_hash": "sha256:" + "1" * 64,
                "manifest_hash": "sha256:" + "2" * 64,
            },
            "disposition": "canonical",
            "quality_status": "pass",
            "as_of": instant,
            "created_at": instant,
            "row_count": 10,
            "partition_count": 1,
            "byte_count": 1024,
            "input_snapshot_ids": ["m6_12_l1_v1"],
            "partitions": [
                {
                    "partition_key": {"month": "2026-07"},
                    "object_hash": "sha256:" + "3" * 64,
                    "schema_hash": "sha256:" + "4" * 64,
                    "row_count": 10,
                    "byte_count": 1024,
                    "effective_start": instant,
                    "effective_end": datetime(2026, 9, 1, tzinfo=UTC),
                    "known_start": instant,
                    "known_end": datetime(2026, 9, 1, tzinfo=UTC),
                    "input_snapshot_ids": ["m6_12_l1_v1"],
                }
            ],
        }
    )

    assert value.partitions[0].partition_key == {"month": "2026-07"}
    assert value.input_snapshot_ids == ["m6_12_l1_v1"]
