from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal, cast

from sqlalchemy import Select, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.time import now_china
from app.jobs.types import JobType
from app.models import BacktestRun, JobRun, ResearchRun
from app.sandbox.protocol import (
    RESEARCH_ENGINE_SEMANTICS_VERSION,
    SANDBOX_PROTOCOL_VERSION,
    SandboxResearchInput,
)
from app.schemas.backtest import (
    PythonBacktestParameterScanRead,
    PythonBacktestRunRead,
    PythonStrategyValidationRead,
    PythonVectorizedParameterScanRead,
    QlibWorkflowRead,
)
from app.services.auth import write_audit
from app.services.research_quality import evaluate_research_quality


class ResearchRunConflictError(RuntimeError):
    pass


class ResearchReviewError(RuntimeError):
    pass


class ResearchReviewConflictError(ResearchReviewError):
    pass


@dataclass(frozen=True)
class ResearchHistoryRecord:
    source_type: Literal["formal", "legacy"]
    run: ResearchRun | BacktestRun


def persist_research_run(
    db: Session,
    *,
    job: JobRun,
    request: SandboxResearchInput,
    result: dict[str, object],
    settings: Settings,
) -> ResearchRun:
    existing = db.scalar(select(ResearchRun).where(ResearchRun.job_run_id == job.id))
    result_hash = canonical_hash(result)
    if existing is not None:
        if existing.input_hash != job.input_hash or existing.result_hash != result_hash:
            raise ResearchRunConflictError("同一异步任务已关联不同输入或结果的研究运行。")
        if existing.quality_status == "unknown":
            quality_gate = evaluate_research_quality(job, result)
            existing.quality_status = quality_gate.status
            existing.quality_findings = quality_gate.findings
            existing.quality_policy_version = quality_gate.policy_version
            existing.quality_policy_snapshot = quality_gate.policy_snapshot
            db.flush()
        return existing

    metadata = extract_result_metadata(job, result)
    quality_gate = evaluate_research_quality(job, result)
    environment_evidence = {
        "environment_id": settings.research_environment_id,
        "sandbox_backend": settings.research_sandbox_backend,
        "protocol_version": SANDBOX_PROTOCOL_VERSION,
        "engine": metadata["engine"],
        "engine_semantics_version": RESEARCH_ENGINE_SEMANTICS_VERSION,
    }
    engine_dependencies = metadata.get("engine_dependencies")
    if isinstance(engine_dependencies, dict) and engine_dependencies:
        environment_evidence["engine_dependencies"] = engine_dependencies
    environment_hash = canonical_hash(environment_evidence)
    snapshot_hash = canonical_hash(
        request.model_dump(
            mode="json",
            include={
                "bars_by_symbol",
                "instrument_ids_by_symbol",
                "data_item_records",
                "data_dependencies",
            },
        )
    )
    payload = request.payload
    finished_at = now_china()
    research_run = ResearchRun(
        job_run_id=job.id,
        owner_user_id=job.owner_user_id,
        run_type=job.job_type,
        name=str(payload["name"]),
        status="completed",
        review_status="pending",
        quality_status=quality_gate.status,
        quality_findings=quality_gate.findings,
        quality_policy_version=quality_gate.policy_version,
        quality_policy_snapshot=quality_gate.policy_snapshot,
        engine=str(metadata["engine"]),
        market=str(payload["market"]),
        universe={
            "symbols": list(payload["symbols"]),
            "instrument_ids_by_symbol": {
                symbol: request.instrument_ids_by_symbol.get(symbol)
                for symbol in payload["symbols"]
            },
        },
        start_date=date.fromisoformat(str(payload["start_date"])),
        end_date=date.fromisoformat(str(payload["end_date"])),
        parameters=metadata["parameters"],
        data_items=list(payload.get("data_items", [])),
        metrics=metadata["metrics"],
        summary=str(metadata["summary"]),
        input_hash=job.input_hash,
        code_hash=research_definition_hash(job),
        dataset_snapshot_hash=snapshot_hash,
        dataset_snapshot_id=(
            str(job.payload["dataset_snapshot_id"])
            if job.payload.get("dataset_snapshot_id")
            else None
        ),
        dataset_release_id=(
            str(job.payload["dataset_release_id"])
            if job.payload.get("dataset_release_id")
            else None
        ),
        dataset_read_mode=str(
            job.payload.get("dataset_read_mode", "legacy_hot_projection")
        ),
        dataset_query_summary=(
            dict(job.payload["dataset_query_summary"])
            if isinstance(job.payload.get("dataset_query_summary"), dict)
            else {}
        ),
        environment_hash=environment_hash,
        result_hash=result_hash,
        started_at=job.started_at or finished_at,
        finished_at=finished_at,
    )
    db.add(research_run)
    db.flush()
    return research_run


def extract_quality_gate(
    job: JobRun,
    result: dict[str, object],
) -> tuple[str, list[dict[str, Any]]]:
    quality_gate = evaluate_research_quality(job, result)
    return quality_gate.status, quality_gate.findings


def extract_result_metadata(
    job: JobRun,
    result: dict[str, object],
) -> dict[str, Any]:
    if job.job_type == JobType.PYTHON_BACKTEST.value:
        run = PythonBacktestRunRead.model_validate(result)
        return {
            "engine": run.engine,
            "parameters": run.parameters,
            "metrics": run.metrics,
            "summary": run.summary,
        }
    if job.job_type == JobType.PYTHON_PARAMETER_SCAN.value:
        scan = PythonBacktestParameterScanRead.model_validate(result)
        best_metrics = scan.results[0].run.metrics if scan.results else {}
        return {
            "engine": "wealthquant_python_parameter_scan_v1",
            "parameters": {
                "base": dict(request_parameters(job)),
                "grid": job.payload.get("parameter_grid", {}),
                "best": scan.best_parameters,
                "sort_metric": scan.sort_metric,
            },
            "metrics": best_metrics,
            "summary": scan.summary,
        }
    if job.job_type == JobType.PYTHON_VECTORIZED_SCAN.value:
        vectorized_scan = PythonVectorizedParameterScanRead.model_validate(result)
        selected = next(
            (
                candidate
                for candidate in vectorized_scan.results
                if candidate.exact_rank == 1 and candidate.event_run is not None
            ),
            None,
        )
        return {
            "engine": vectorized_scan.engine,
            "engine_dependencies": {
                vectorized_scan.order_replay.candidate_package: (
                    vectorized_scan.order_replay.candidate_version
                ),
            },
            "parameters": {
                "base": vectorized_scan.parameters,
                "grid": vectorized_scan.parameter_grid,
                "best": vectorized_scan.best_parameters,
                "sort_metric": vectorized_scan.sort_metric,
                "shortlist_size": vectorized_scan.shortlist_size,
                "contract": vectorized_scan.contract,
            },
            "metrics": {
                **(selected.event_metrics or {} if selected is not None else {}),
                "candidate_count": vectorized_scan.candidate_count,
                "exact_candidate_count": vectorized_scan.exact_candidate_count,
                "contract_status": vectorized_scan.contract_status,
                "point_in_time_audit_status": vectorized_scan.point_in_time_audit.status,
                "signal_comparison_status": vectorized_scan.signal_comparison.status,
                "order_replay_status": vectorized_scan.order_replay.status,
                "promotion_eligible": vectorized_scan.promotion_eligible,
            },
            "summary": vectorized_scan.summary,
        }
    if job.job_type == JobType.PYTHON_STRATEGY_VALIDATION.value:
        validation = PythonStrategyValidationRead.model_validate(result)
        return {
            "engine": validation.engine,
            "engine_dependencies": {
                validation.engine_comparison.candidate_package: (
                    validation.engine_comparison.candidate_version
                ),
            },
            "parameters": {
                "base": validation.parameters,
                "grid": validation.parameter_grid,
                "sort_metric": validation.sort_metric,
                "training_days": validation.training_days,
                "test_days": validation.test_days,
                "step_days": validation.step_days,
                "minimum_folds": validation.minimum_folds,
                "anchored_training": validation.anchored_training,
                "cost_multipliers": [str(value) for value in validation.cost_multipliers],
            },
            "metrics": {
                **validation.aggregate_metrics,
                "acceptance_status": validation.acceptance_status,
                "parameter_stability": validation.parameter_stability.get("score"),
                "fold_count": validation.fold_count,
                "engine_comparison_status": validation.engine_comparison.status,
                "engine_comparison_contract": validation.engine_comparison.contract,
                "engine_candidate": validation.engine_comparison.candidate_engine,
            },
            "summary": validation.summary,
        }
    if job.job_type == JobType.QLIB_WORKFLOW.value:
        workflow = QlibWorkflowRead.model_validate(result)
        return {
            "engine": workflow.engine,
            "engine_dependencies": {
                "pyqlib": str(workflow.qlib_recorder.get("qlib_version", "unknown")),
            },
            "parameters": {
                "model": workflow.model,
                "model_parameters": workflow.model_parameters,
                "feature_set": workflow.feature_set,
                "label_definition": workflow.label_definition,
                "segments": workflow.segments,
                "contract": workflow.contract,
            },
            "metrics": workflow.metrics,
            "summary": workflow.summary,
        }
    raise ValueError(f"不支持的研究任务类型：{job.job_type}")


def request_parameters(job: JobRun) -> dict[str, Any]:
    value = job.payload.get("parameters", {})
    return value if isinstance(value, dict) else {}


def research_definition_hash(job: JobRun) -> str:
    code = job.payload.get("code")
    if isinstance(code, str):
        return hashlib.sha256(code.encode("utf-8")).hexdigest()
    definition = {
        key: value
        for key, value in job.payload.items()
        if key
        in {
            "model",
            "model_parameters",
            "feature_set",
            "label_horizon_sessions",
            "purge_sessions",
            "seed",
            "train",
            "valid",
            "test",
        }
    }
    return canonical_hash(definition)


def canonical_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def get_research_run_for_user(
    db: Session,
    *,
    research_run_id: str,
    owner_user_id: str,
) -> ResearchRun | None:
    return db.scalar(
        select(ResearchRun).where(
            ResearchRun.id == research_run_id,
            ResearchRun.owner_user_id == owner_user_id,
        )
    )


def list_research_runs_for_user(
    db: Session,
    *,
    owner_user_id: str,
    run_type: str | None = None,
    review_status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ResearchRun]:
    statement: Select[tuple[ResearchRun]] = (
        select(ResearchRun)
        .where(ResearchRun.owner_user_id == owner_user_id)
        .order_by(ResearchRun.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    if run_type is not None:
        statement = statement.where(ResearchRun.run_type == run_type)
    if review_status is not None:
        statement = statement.where(ResearchRun.review_status == review_status)
    return list(db.scalars(statement).all())


def list_research_history_for_user(
    db: Session,
    *,
    owner_user_id: str,
    source_type: Literal["formal", "legacy"] | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[ResearchHistoryRecord]:
    window = limit + offset
    records: list[ResearchHistoryRecord] = []
    if source_type in {None, "formal"}:
        formal_runs = db.scalars(
            select(ResearchRun)
            .options(selectinload(ResearchRun.artifacts))
            .where(ResearchRun.owner_user_id == owner_user_id)
            .order_by(ResearchRun.created_at.desc())
            .limit(window)
        )
        records.extend(ResearchHistoryRecord(source_type="formal", run=run) for run in formal_runs)
    if source_type in {None, "legacy"}:
        legacy_runs = db.scalars(
            select(BacktestRun)
            .options(selectinload(BacktestRun.report))
            .where(
                or_(
                    BacktestRun.owner_user_id == owner_user_id,
                    BacktestRun.owner_user_id.is_(None),
                )
            )
            .order_by(BacktestRun.created_at.desc())
            .limit(window)
        )
        records.extend(ResearchHistoryRecord(source_type="legacy", run=run) for run in legacy_runs)
    records.sort(key=lambda record: record.run.created_at, reverse=True)
    return records[offset:window]


def review_research_run(
    db: Session,
    *,
    research_run: ResearchRun,
    reviewer_user_id: str,
    target_status: str,
    note: str | None,
    expected_version: int,
) -> ResearchRun:
    normalized_note = note.strip() if note else None
    if research_run.review_version != expected_version:
        raise ResearchReviewConflictError("研究运行的复核状态已更新，请刷新后重试。")
    if target_status == research_run.review_status:
        if normalized_note == research_run.review_note:
            return research_run
        raise ResearchReviewError("复核状态未变化；如需修改结论，请先重新打开复核。")
    if research_run.review_status == "pending":
        if target_status not in {"approved", "rejected"}:
            raise ResearchReviewError("待复核状态只能通过或驳回。")
    elif target_status != "pending":
        raise ResearchReviewError("已复核的研究运行只能重新打开复核。")

    if target_status == "approved" and research_run.quality_status not in {
        "ready",
        "review",
    }:
        raise ResearchReviewError("研究质量门禁存在阻断项，不能批准该研究运行。")
    if target_status in {"pending", "rejected"} and (
        normalized_note is None or len(normalized_note) < 5
    ):
        action = "重新打开" if target_status == "pending" else "驳回"
        raise ResearchReviewError(f"{action}复核时请填写至少 5 个字符的说明。")

    old_status = research_run.review_status
    reviewed_at = now_china()
    statement = (
        update(ResearchRun)
        .where(
            ResearchRun.id == research_run.id,
            ResearchRun.review_version == expected_version,
        )
        .values(
            review_status=target_status,
            review_note=normalized_note,
            reviewed_at=reviewed_at,
            reviewed_by_user_id=reviewer_user_id,
            review_version=expected_version + 1,
        )
        .execution_options(synchronize_session=False)
    )
    result = cast(CursorResult[Any], db.execute(statement))
    if result.rowcount != 1:
        raise ResearchReviewConflictError("研究运行的复核状态已更新，请刷新后重试。")
    write_audit(
        db,
        action="research.run_review",
        entity_type="research_run",
        entity_id=research_run.id,
        user_id=reviewer_user_id,
        message="研究运行复核状态已更新。",
        details={
            "from_status": old_status,
            "to_status": target_status,
            "quality_status": research_run.quality_status,
            "review_version": expected_version + 1,
            "note": normalized_note,
        },
    )
    if target_status in {"pending", "rejected"}:
        from app.services.strategy_promotions import (
            revoke_promotions_for_research_run,
        )

        revoke_promotions_for_research_run(
            db,
            research_run_id=research_run.id,
            user_id=reviewer_user_id,
            reason=(
                "关联研究运行已重新打开复核。"
                if target_status == "pending"
                else "关联研究运行已被驳回。"
            ),
        )
    db.flush()
    db.refresh(research_run)
    return research_run
