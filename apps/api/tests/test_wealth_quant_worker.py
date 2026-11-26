from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import cast

from sqlalchemy import Table, create_engine
from sqlalchemy.orm import Session

from app.application.quant_gateway import (
    QuantBacktestResult,
    QuantDataBuildResult,
    QuantDataSnapshotSummary,
    QuantGateway,
    QuantGatewayDependencyError,
    QuantSnapshotIdentity,
)
from app.jobs.types import JobStatus, JobType
from app.models.job import JobRun, JobStep
from app.services.jobs import claim_job, create_job, recover_stale_jobs
from app.services.quant_jobs import execute_quant_job
from app.workers.dispatcher import CeleryJobDispatcher


def _session() -> Session:
    engine = create_engine("sqlite://")
    cast(Table, JobRun.__table__).create(engine)
    cast(Table, JobStep.__table__).create(engine)
    return Session(engine)


def _result() -> QuantDataBuildResult:
    return QuantDataBuildResult(
        snapshot=QuantDataSnapshotSummary(
            identity=QuantSnapshotIdentity(
                snapshot_id="m6_7_worker_snapshot",
                asset_key="m6_7_worker_data",
                layer="source_replica",
                contract_version=1,
                contract_hash="sha256:" + "1" * 64,
                manifest_hash="sha256:" + "2" * 64,
            ),
            disposition="canonical",
            quality_status="pass",
            as_of=datetime(2026, 1, 1, tzinfo=UTC),
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
            row_count=10,
            partition_count=1,
        ),
        reused_existing_manifest=False,
    )


class _DataGateway:
    calls = 0

    def build_data_snapshot(self, request):  # type: ignore[no-untyped-def]
        self.calls += 1
        assert request.snapshot_write == {"snapshot_id": "m6_7_worker_snapshot"}
        return _result()


class _UnavailableGateway:
    def build_data_snapshot(self, request):  # type: ignore[no-untyped-def]
        raise QuantGatewayDependencyError("测试依赖不可用")


class _BacktestGateway:
    def run_backtest(self, request):  # type: ignore[no-untyped-def]
        assert request.spec.backtest_id == "m6_7_worker_backtest"
        return QuantBacktestResult(
            result_hash="sha256:" + "3" * 64,
            total_return=0.0,
            maximum_drawdown=0.0,
            turnover=0.0,
            fill_count=0,
            blocked_count=0,
            final_equity=Decimal("100000"),
            final_positions={},
            fill_reasons=(),
        )


def test_native_quant_worker_is_idempotent_and_persists_checkpoint() -> None:
    db = _session()
    gateway = _DataGateway()
    creation = create_job(
        db,
        owner_user_id="user-m6-7",
        job_type=JobType.QUANT_DATA_BUILD,
        payload={"snapshot_write": {"snapshot_id": "m6_7_worker_snapshot"}},
        queue="research",
        idempotency_key="m6-7-data-build",
        max_attempts=2,
    )
    db.commit()

    completed = execute_quant_job(
        db,
        creation.job.id,
        gateway=cast(QuantGateway, gateway),
    )
    repeated = execute_quant_job(
        db,
        creation.job.id,
        gateway=cast(QuantGateway, gateway),
    )

    assert completed is not None
    assert completed.status == JobStatus.SUCCEEDED.value
    assert completed.result is not None
    assert completed.result["checkpoint"] == {
        "kind": "snapshot_manifest",
        "identity": "m6_7_worker_snapshot",
        "content_hash": "sha256:" + "2" * 64,
    }
    assert repeated is None
    assert gateway.calls == 1


def test_native_quant_worker_recovers_stale_attempt_and_maps_dependency_error() -> None:
    db = _session()
    creation = create_job(
        db,
        owner_user_id="user-m6-7",
        job_type=JobType.QUANT_DATA_BUILD,
        payload={"snapshot_write": {"snapshot_id": "m6_7_worker_snapshot"}},
        queue="research",
        max_attempts=2,
    )
    claimed = claim_job(db, creation.job.id)
    assert claimed is not None
    claimed.heartbeat_at = datetime.now(UTC) - timedelta(hours=1)
    db.commit()

    recovery = recover_stale_jobs(
        db,
        stale_before=datetime.now(UTC) - timedelta(minutes=5),
    )
    db.commit()
    failed = execute_quant_job(
        db,
        creation.job.id,
        gateway=cast(QuantGateway, _UnavailableGateway()),
    )

    assert recovery.requeued == [creation.job]
    assert failed is not None
    assert failed.status == JobStatus.FAILED.value
    assert failed.attempt == 2
    assert failed.error_code == "wealth_quant_dependency_unavailable"


def test_native_quant_backtest_uses_same_checkpoint_and_job_lifecycle() -> None:
    db = _session()
    trade_day = date(2026, 1, 5)
    creation = create_job(
        db,
        owner_user_id="user-m6-7",
        job_type=JobType.QUANT_BACKTEST,
        payload={
            "backtest": {
                "spec": {
                    "backtest_id": "m6_7_worker_backtest",
                    "dataset": {
                        "snapshot_id": "m6_7_l4_v1",
                        "asset_key": "m6_7_l4",
                        "layer": "application_dataset",
                        "contract_version": 1,
                        "contract_hash": "sha256:" + "1" * 64,
                        "manifest_hash": "sha256:" + "2" * 64,
                    },
                    "strategy_name": "no-orders",
                    "strategy_version": "1",
                    "start_date": trade_day.isoformat(),
                    "end_date": trade_day.isoformat(),
                    "initial_cash": "100000",
                },
                "bars": [
                    {
                        "instrument_id": "asset-a",
                        "trade_date": trade_day.isoformat(),
                        "open": "10",
                        "close": "10",
                        "volume": 1000,
                    }
                ],
                "orders": [],
            }
        },
        queue="research",
        max_attempts=2,
    )
    db.commit()

    completed = execute_quant_job(
        db,
        creation.job.id,
        gateway=cast(QuantGateway, _BacktestGateway()),
    )

    assert completed is not None
    assert completed.status == JobStatus.SUCCEEDED.value
    assert completed.result is not None
    assert completed.result["checkpoint"] == {
        "kind": "backtest_result",
        "identity": "m6_7_worker_backtest",
        "content_hash": "sha256:" + "3" * 64,
    }


def test_dispatcher_routes_native_jobs_to_isolated_quant_task(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    calls: list[tuple[str, list[str]]] = []

    def send_task(name: str, *, args: list[str]) -> SimpleNamespace:
        calls.append((name, args))
        return SimpleNamespace(id="celery-m6-7")

    monkeypatch.setattr("app.workers.dispatcher.celery_app.send_task", send_task)

    import pytest

    from app.application.quant_authority import QuantAuthorityBlockedError

    with pytest.raises(QuantAuthorityBlockedError):
        CeleryJobDispatcher().dispatch("job-m6-7", JobType.QUANT_MODEL_TRAIN)
    assert calls == []
