from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.artifacts.storage import LocalObjectStorage
from app.core.config import Settings
from app.core.time import now_china
from app.db.base import Base
from app.models import JobRun, ResearchRun, User
from app.services.external_factor_artifacts import (
    ExternalFactorArtifactError,
    attach_external_factor_artifact,
)


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    engine = engine.execution_options(schema_translate_map={"data_platform": None})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


def seed_pending_run(db: Session) -> tuple[User, ResearchRun]:
    user = User(
        email="external-factor@example.com",
        display_name="外部因子测试",
        password_hash="test",
        is_active=True,
    )
    db.add(user)
    db.flush()
    timestamp = now_china()
    job = JobRun(
        owner_user_id=user.id,
        job_type="python_backtest",
        queue="research",
        status="succeeded",
        progress=100,
        input_hash="1" * 64,
        payload={},
        result={},
        started_at=timestamp,
        finished_at=timestamp,
    )
    db.add(job)
    db.flush()
    run = ResearchRun(
        job_run_id=job.id,
        owner_user_id=user.id,
        run_type="python_backtest",
        name="Qlib 外部因子",
        status="completed",
        review_status="pending",
        quality_status="ready",
        quality_findings=[],
        quality_policy_version="personal-medium-low-frequency-v1",
        quality_policy_snapshot={},
        engine="qlib",
        market="CN",
        universe={
            "symbols": ["600000.SS", "600001.SS", "600002.SS"],
            "instrument_ids_by_symbol": {
                "600000.SS": "instrument-0",
                "600001.SS": "instrument-1",
                "600002.SS": "instrument-2",
            },
        },
        start_date=date(2026, 1, 1),
        end_date=date(2026, 7, 18),
        parameters={},
        data_items=[],
        metrics={},
        summary="外部转换测试。",
        input_hash="1" * 64,
        code_hash="2" * 64,
        dataset_snapshot_hash="3" * 64,
        environment_hash="4" * 64,
        result_hash="5" * 64,
        started_at=timestamp,
        finished_at=timestamp,
    )
    db.add(run)
    db.flush()
    return user, run


def test_external_artifact_is_attached_before_review_and_is_idempotent(
    tmp_path: Path,
) -> None:
    db = build_session()
    user, run = seed_pending_run(db)
    storage = LocalObjectStorage(str(tmp_path))
    payload = build_payload()

    first = attach_external_factor_artifact(
        db,
        research_run=run,
        owner_user_id=user.id,
        payload=payload,
        settings=Settings(artifact_local_root=str(tmp_path)),
        storage=storage,
    )
    second = attach_external_factor_artifact(
        db,
        research_run=run,
        owner_user_id=user.id,
        payload=payload,
        settings=Settings(artifact_local_root=str(tmp_path)),
        storage=storage,
    )

    assert second.id == first.id
    assert first.kind == "factor_exposures"
    assert first.row_count == 3
    assert run.quality_status == "review"
    assert run.quality_findings[-1]["code"] == (
        "external_factor_artifact_requires_review"
    )


def test_external_artifact_cannot_replace_evidence_or_bypass_review(
    tmp_path: Path,
) -> None:
    db = build_session()
    user, run = seed_pending_run(db)
    storage = LocalObjectStorage(str(tmp_path))
    settings = Settings(artifact_local_root=str(tmp_path))
    attach_external_factor_artifact(
        db,
        research_run=run,
        owner_user_id=user.id,
        payload=build_payload(),
        settings=settings,
        storage=storage,
    )
    changed = build_payload()
    changed["converter"]["version"] = "changed"
    with pytest.raises(ExternalFactorArtifactError, match="不能覆盖"):
        attach_external_factor_artifact(
            db,
            research_run=run,
            owner_user_id=user.id,
            payload=changed,
            settings=settings,
            storage=storage,
        )

    run.review_status = "approved"
    db.flush()
    with pytest.raises(ExternalFactorArtifactError, match="批准前"):
        attach_external_factor_artifact(
            db,
            research_run=run,
            owner_user_id=user.id,
            payload=build_payload(),
            settings=settings,
            storage=storage,
        )


def build_payload() -> dict[str, object]:
    return {
        "schema_version": 1,
        "contract": "wealthquant.factor-exposures.v1",
        "normalization": "zscore",
        "converter": {
            "version": "wealthquant-qlib-factor-converter-v1",
        },
        "records": [
            {
                "trade_date": "2026-07-18",
                "values": {
                    "record_type": "factor_exposure",
                    "contract": "wealthquant.factor-exposure-record.v1",
                    "instrument_id": f"instrument-{index}",
                    "market": "CN",
                    "symbol": f"60000{index}.SS",
                    "factor_code": "quality_zscore",
                    "factor_name": "质量 Z 分数",
                    "factor_formula": "zscore(quality)",
                    "exposure": exposure,
                    "observation_count": 3,
                    "normalization": "zscore",
                },
            }
            for index, exposure in enumerate([-1.224744871, 0, 1.224744871])
        ],
    }
