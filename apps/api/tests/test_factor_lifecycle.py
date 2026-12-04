"""因子阶段以固定研究范围为单位，状态更新和授权均可回归验证。"""

from datetime import UTC, date, datetime
from pathlib import Path
from runpy import run_path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies.data_platform import get_data_platform_principal, get_factor_lifecycles
from app.application.factor_lifecycle import FactorLifecycles
from app.application.factor_study_evidence import register_factor_study
from app.application.input_configuration import InputConfigurationConflictError
from app.application.source_control_contracts import (
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogValidationError,
)
from app.infrastructure.wealth_quant.factor_research import monitor_factor
from app.main import create_app
from app.models.factor_lifecycle import (
    FactorLifecycleEvent,
    FactorLifecycleRecord,
    FactorStudyEvidence,
)
from app.models.fixed_data import FixedDataAccessReference

_AUTHOR = CatalogPrincipal("user:factor-author", frozenset({"researcher"}))
_READER = CatalogPrincipal("user:factor-reader", frozenset({"viewer"}))
_HASH = "sha256:" + "f" * 64


def _study(
    db, start, end, version, identifier, *, rank_ic=0.12, center=0.5, holdout=True,
    environment="benchmark_up",
):
    scope = {
        "object_type": "stock",
        "symbols": ["000001.SZ", "600000.SH"],
        "group_codes": [],
        "group_kind": None,
        "group_known_at": None,
        "start": date.fromisoformat(start),
        "end": date.fromisoformat(end),
        "horizon": 5,
        "direction": 1,
        "bucket_count": 2,
        "statement_use": "verified",
        "market_environment": environment,
        "holdout_start": date.fromisoformat(start).replace(day=2) if holdout else None,
    }
    result = {
        "scope": scope,
        "evaluation": {
            "evaluation_id": "sha256:" + identifier * 64,
            "rank_ic": rank_ic,
            "paired_count": 24,
            "ic_section_count": 12,
            "sample_start": scope["holdout_start"] or scope["start"],
            "sample_end": scope["end"],
            "cutoff": datetime(2026, 12, 1, tzinfo=UTC),
            "coverage": {"coverage_rate": 0.95, "timing_status": "passed"},
            "lifecycle_evidence": {
                "definition_version": 1,
                "definition_hash": _HASH,
                "benchmark": "000985.CSI",
                "median": center,
                "iqr": 1.0,
                "sample_count": 25,
                "sample_dates": [start],
                "standard_versions": {"factor.daily_prices": version},
            },
        },
    }
    return register_factor_study(
        db,
        _AUTHOR,
        result,
        workspace_key="",
        allowed_versions=(version,),
        definition_id="total_return_20d",
        factor_id="security.momentum.return",
        definition_hash=_HASH,
    )["lifecycle_study_id"]


def test固定范围需要逐层复核并记录监控与暂停历史():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    for table in (
        FixedDataAccessReference,
        FactorStudyEvidence,
        FactorLifecycleRecord,
        FactorLifecycleEvent,
    ):
        table.__table__.create(engine)
    sessions = sessionmaker(engine)
    old, new = ("sha256:" + character * 64 for character in ("a", "b"))
    with sessions.begin() as db:
        for version in (old, new):
            db.add(
                FixedDataAccessReference(
                    item_code="cn_a_daily_bars",
                    version_id=version,
                    workspace_key="",
                    label="固定测试范围",
                    owner_subject=_AUTHOR.subject,
                    shared=False,
                )
            )
        baseline = _study(db, "2026-07-01", "2026-09-01", old, "1", holdout=False)
        validated = _study(db, "2026-07-01", "2026-09-01", old, "2")
        later = _study(db, "2026-09-01", "2026-11-01", new, "3", rank_ic=0.01, center=2.0)
        other = _study(
            db, "2026-09-01", "2026-11-01", new, "4", environment="benchmark_down"
        )
    lifecycle = FactorLifecycles(sessions, monitor_factor)
    record = lifecycle.create(_AUTHOR, baseline, "登记动量研究。")
    identifier = record["id"]
    assert record["stage"] == "candidate"
    assert lifecycle.create(_AUTHOR, baseline, "再次打开。")["id"] == identifier

    def send(action, revision, *, evidence=None, policy=None, study_id=None):
        return lifecycle.act(
            _AUTHOR, identifier, action, expected_revision=revision, reason="复核范围。",
            evidence=evidence or {}, policy=policy, study_id=study_id,
        )

    with pytest.raises(CatalogValidationError):
        send("advance", 1)
    assert send("advance", 1, evidence={"unit_tests": _HASH, "golden_dataset": _HASH})[
        "stage"
    ] == "implemented"
    with pytest.raises(InputConfigurationConflictError):
        send("advance", 1)
    with pytest.raises(CatalogValidationError):
        send("advance", 2, evidence={"holdout_review": _HASH})
    assert send("advance", 2, evidence={"holdout_review": _HASH}, study_id=validated)[
        "stage"
    ] == "validated"
    assert send("advance", 3, evidence={"incremental": _HASH, "robustness": _HASH})[
        "stage"
    ] == "approved"
    monitoring = send("advance", 4, policy={
        "interval_days": 30, "max_rank_ic_drop": 0.05,
        "max_coverage_drop": 0.05, "max_iqr_shift": 1.0,
    })
    assert monitoring["next_review_at"]
    for report in (validated, other):
        with pytest.raises(CatalogValidationError):
            send("observe", 5, study_id=report)
    observation = send("observe", 5, study_id=later)
    event = observation["events"][-1]
    assert event["stage"] == "monitoring"
    assert event["context"]["alerts"] == ["rank_ic_decay", "distribution_shift"]
    assert event["context"]["versions_changed"] is True
    independent = lifecycle.create(_AUTHOR, other, "登记下跌环境。")
    assert independent["stage"] == "candidate" and independent["id"] != identifier
    assert send("pause", 6)["stage"] == "paused"
    assert send("resume", 7)["stage"] == "monitoring"
    with pytest.raises(CatalogPermissionDeniedError):
        lifecycle.create(_READER, baseline, "缺少变更权限。")
    app = create_app()
    principal = _AUTHOR
    app.dependency_overrides[get_data_platform_principal] = lambda: principal
    app.dependency_overrides[get_factor_lifecycles] = lambda: lifecycle
    path = "/api/v1/data/factor-lifecycles"
    with TestClient(app) as client:
        assert client.get(f"{path}/total_return_20d").json()["records"][0]["stage"] == "monitoring"
        assert client.post(path, json={"study_id": baseline}).status_code == 404
        assert client.post(f"{path}/{identifier}/actions", json={}).status_code == 404
        principal = _READER
        read = client.get(f"{path}/total_return_20d").json()
        assert read["studies"] == read["records"] == []
        principal = _AUTHOR
        with sessions.begin() as db:
            ref = db.query(FixedDataAccessReference).filter_by(version_id=old).one()
            db.delete(ref)
        read = client.get(f"{path}/total_return_20d").json()
        assert read["records"][0]["study"] is None
        assert send("deprecate", 8)["stage"] == "deprecated"
        with pytest.raises((CatalogNotFoundError, CatalogValidationError)):
            send("resume", 9)
    engine.dispose()


def test生命周期迁移可新增及移除三张新增表():
    path = (
        Path(__file__).resolve().parents[1] / "alembic/versions/20261204_0183_factor_lifecycle.py"
    )
    migration = run_path(str(path))
    engine = create_engine("sqlite://")
    with engine.begin() as connection, Operations.context(MigrationContext.configure(connection)):
        migration["upgrade"]()
        assert set(inspect(connection).get_table_names()) == {
            "factor_study_evidence",
            "factor_lifecycles",
            "factor_lifecycle_events",
        }
        migration["downgrade"]()
        assert inspect(connection).get_table_names() == []
    engine.dispose()
