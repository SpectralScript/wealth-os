from __future__ import annotations

import gzip
import hashlib
import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.artifacts import ObjectStorage, build_object_storage
from app.core.config import Settings
from app.core.time import now_china
from app.models import JobRun, ResearchRun, RunArtifact
from app.sandbox.protocol import (
    RESEARCH_ENGINE_SEMANTICS_VERSION,
    SANDBOX_PROTOCOL_VERSION,
    SandboxResearchInput,
)


class ArtifactConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class ArtifactPayload:
    kind: str
    value: object
    row_count: int | None
    metadata: dict[str, Any]


def persist_research_artifacts(
    db: Session,
    *,
    research_run: ResearchRun,
    job: JobRun,
    request: SandboxResearchInput,
    result: dict[str, object],
    stdout_log: str,
    stderr_log: str,
    settings: Settings,
    storage: ObjectStorage | None = None,
) -> list[RunArtifact]:
    object_storage = storage or build_object_storage(settings)
    artifacts: list[RunArtifact] = []
    payloads = [
        *build_provenance_artifact_payloads(
            research_run=research_run,
            job=job,
            request=request,
            stdout_log=stdout_log,
            stderr_log=stderr_log,
            settings=settings,
        ),
        *build_result_artifact_payloads(research_run.run_type, result),
    ]
    for payload in payloads:
        existing = db.scalar(
            select(RunArtifact).where(
                RunArtifact.research_run_id == research_run.id,
                RunArtifact.kind == payload.kind,
            )
        )
        encoded = encode_artifact(payload.value)
        encoded_sha256 = hashlib.sha256(encoded).hexdigest()
        object_key = (
            f"research/{research_run.owner_user_id}/"
            f"{research_run.job_run_id}/{payload.kind}.json.gz"
        )
        if existing is not None:
            if existing.object_key != object_key or existing.sha256 != encoded_sha256:
                raise ArtifactConflictError(f"研究制品 {payload.kind} 已存在不同内容。")
            artifacts.append(existing)
            continue
        stored = object_storage.put_bytes(
            object_key=object_key,
            content=encoded,
            media_type="application/json",
            content_encoding="gzip",
        )
        artifact = RunArtifact(
            research_run_id=research_run.id,
            kind=payload.kind,
            storage_backend=stored.backend,
            bucket=stored.bucket,
            object_key=stored.object_key,
            media_type="application/json",
            content_encoding="gzip",
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            row_count=payload.row_count,
            artifact_metadata=payload.metadata,
        )
        db.add(artifact)
        db.flush()
        artifacts.append(artifact)
    return artifacts


def build_result_artifact_payloads(
    run_type: str,
    result: dict[str, object],
) -> list[ArtifactPayload]:
    payloads = [
        ArtifactPayload(
            kind="result",
            value=result,
            row_count=None,
            metadata={"contract": run_type},
        )
    ]
    for kind in ("equity", "trades", "records"):
        value = result.get(kind)
        if isinstance(value, list):
            payloads.append(
                ArtifactPayload(
                    kind=kind,
                    value=value,
                    row_count=len(value),
                    metadata={},
                )
            )
    factor_records = _extract_factor_exposure_records(result.get("records"))
    if factor_records:
        factor_code_values: set[str] = set()
        for item in factor_records:
            values = item.get("values")
            if isinstance(values, dict) and values.get("factor_code") is not None:
                factor_code_values.add(str(values["factor_code"]))
        factor_codes = sorted(factor_code_values)
        as_of_dates = sorted({str(item["trade_date"]) for item in factor_records})
        payloads.append(
            ArtifactPayload(
                kind="factor_exposures",
                value={
                    "schema_version": 1,
                    "contract": "wealthquant.factor-exposures.v1",
                    "normalization": "zscore",
                    "records": factor_records,
                },
                row_count=len(factor_records),
                metadata={
                    "contract": "wealthquant.factor-exposures.v1",
                    "normalization": "zscore",
                    "factor_codes": factor_codes,
                    "first_as_of": as_of_dates[0],
                    "last_as_of": as_of_dates[-1],
                },
            )
        )
    scan_results = result.get("results")
    if isinstance(scan_results, list):
        payloads.append(
            ArtifactPayload(
                kind="parameter_scan",
                value=scan_results,
                row_count=len(scan_results),
                metadata={
                    "sort_metric": result.get("sort_metric"),
                    "candidate_count": result.get("candidate_count"),
                },
            )
        )
    selected_target_weights = result.get("selected_target_weights")
    if isinstance(selected_target_weights, list):
        point_in_time_audit = result.get("point_in_time_audit")
        payloads.append(
            ArtifactPayload(
                kind="target_weights",
                value={
                    "contract": result.get("contract"),
                    "best_parameters": result.get("best_parameters"),
                    "points": selected_target_weights,
                },
                row_count=len(selected_target_weights),
                metadata={
                    "contract": result.get("contract"),
                    "point_in_time_audit_status": (
                        point_in_time_audit.get("status")
                        if isinstance(point_in_time_audit, dict)
                        else None
                    ),
                },
            )
        )
        payloads.append(
            ArtifactPayload(
                kind="dual_path_validation",
                value={
                    "contract_status": result.get("contract_status"),
                    "promotion_eligible": result.get("promotion_eligible"),
                    "point_in_time_audit": result.get("point_in_time_audit"),
                    "signal_comparison": result.get("signal_comparison"),
                    "order_replay": result.get("order_replay"),
                    "cost_model": result.get("cost_model"),
                    "findings": result.get("findings"),
                    "disclosure": result.get("disclosure"),
                },
                row_count=None,
                metadata={
                    "contract": result.get("contract"),
                    "contract_status": result.get("contract_status"),
                    "promotion_eligible": result.get("promotion_eligible"),
                },
            )
        )
    validation_folds = result.get("folds")
    if isinstance(validation_folds, list):
        engine_comparison = result.get("engine_comparison")
        payloads.append(
            ArtifactPayload(
                kind="strategy_validation",
                value={
                    "engine": result.get("engine"),
                    "acceptance_status": result.get("acceptance_status"),
                    "aggregate_metrics": result.get("aggregate_metrics"),
                    "parameter_stability": result.get("parameter_stability"),
                    "cost_stress": result.get("cost_stress"),
                    "engine_comparison": engine_comparison,
                    "findings": result.get("findings"),
                    "folds": validation_folds,
                },
                row_count=len(validation_folds),
                metadata={
                    "engine": result.get("engine"),
                    "acceptance_status": result.get("acceptance_status"),
                    "fold_count": result.get("fold_count"),
                    "minimum_folds": result.get("minimum_folds"),
                    "engine_comparison_status": (
                        engine_comparison.get("status")
                        if isinstance(engine_comparison, dict)
                        else None
                    ),
                },
            )
        )
    if run_type == "qlib_workflow":
        records = result.get("records")
        recorder = result.get("qlib_recorder")
        model_state = result.get("model_state")
        payloads.extend(
            [
                ArtifactPayload(
                    kind="qlib_workflow",
                    value={
                        "contract": result.get("contract"),
                        "engine": result.get("engine"),
                        "model": result.get("model"),
                        "model_parameters": result.get("model_parameters"),
                        "feature_set": result.get("feature_set"),
                        "feature_definitions": result.get("feature_definitions"),
                        "label_definition": result.get("label_definition"),
                        "segments": result.get("segments"),
                        "metrics": result.get("metrics"),
                        "findings": result.get("findings"),
                        "promotion_eligible": result.get("promotion_eligible"),
                        "disclosure": result.get("disclosure"),
                    },
                    row_count=None,
                    metadata={
                        "contract": result.get("contract"),
                        "engine": result.get("engine"),
                        "model": result.get("model"),
                    },
                ),
                ArtifactPayload(
                    kind="qlib_predictions",
                    value=records if isinstance(records, list) else [],
                    row_count=(len(records) if isinstance(records, list) else 0),
                    metadata={
                        "contract": "wealthquant.factor-exposure-record.v1",
                        "normalization": "zscore",
                    },
                ),
                ArtifactPayload(
                    kind="qlib_recorder",
                    value=recorder if isinstance(recorder, dict) else {},
                    row_count=None,
                    metadata={
                        "contract": "wealthquant.qlib-recorder-evidence.v1",
                        "qlib_version": (
                            recorder.get("qlib_version") if isinstance(recorder, dict) else None
                        ),
                    },
                ),
                ArtifactPayload(
                    kind="qlib_model",
                    value=model_state if isinstance(model_state, dict) else {},
                    row_count=None,
                    metadata={
                        "contract": (
                            model_state.get("format") if isinstance(model_state, dict) else None
                        ),
                        "model": result.get("model"),
                    },
                ),
            ]
        )
    return payloads


def _extract_factor_exposure_records(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        return []
    records: list[dict[str, object]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        values = item.get("values")
        if not isinstance(values, dict):
            continue
        if (
            values.get("record_type") != "factor_exposure"
            or values.get("contract") != "wealthquant.factor-exposure-record.v1"
        ):
            continue
        trade_date = item.get("trade_date")
        if trade_date is None:
            continue
        records.append(
            {
                "trade_date": str(trade_date),
                "values": dict(values),
            }
        )
    return records


def build_provenance_artifact_payloads(
    *,
    research_run: ResearchRun,
    job: JobRun,
    request: SandboxResearchInput,
    stdout_log: str,
    stderr_log: str,
    settings: Settings,
) -> list[ArtifactPayload]:
    snapshot = request.model_dump(
        mode="json",
        include={
            "bars_by_symbol",
            "instrument_ids_by_symbol",
            "data_item_records",
            "data_dependencies",
        },
    )
    snapshot_hash = canonical_json_hash(snapshot)
    if snapshot_hash != research_run.dataset_snapshot_hash:
        raise ArtifactConflictError("冻结数据快照与研究运行哈希不一致。")

    symbol_coverage = {
        symbol: {
            "instrument_id": request.instrument_ids_by_symbol.get(symbol),
            "row_count": len(rows),
            "first_trade_date": (rows[0].trade_date.isoformat() if rows else None),
            "last_trade_date": (rows[-1].trade_date.isoformat() if rows else None),
        }
        for symbol, rows in sorted(request.bars_by_symbol.items())
    }
    data_item_coverage = {
        code: {
            "row_count": len(rows),
            "logical_record_count": len({(row.provider_code, row.key_hash) for row in rows}),
            "providers": sorted({row.provider_code for row in rows}),
            "first_effective_at": (
                min(row.effective_at for row in rows).isoformat() if rows else None
            ),
            "last_known_at": (max(row.known_at for row in rows).isoformat() if rows else None),
            "last_ingested_at": (
                max(row.ingested_at for row in rows).isoformat() if rows else None
            ),
        }
        for code, rows in sorted(request.data_item_records.items())
    }
    total_snapshot_rows = sum(len(rows) for rows in request.bars_by_symbol.values()) + sum(
        len(rows) for rows in request.data_item_records.values()
    )
    manifest = {
        "schema_version": 3,
        "protocol_version": SANDBOX_PROTOCOL_VERSION,
        "temporal_semantics": {
            "effective_at": "业务事实开始生效的时间",
            "known_at": "市场参与者最早可知的时间",
            "ingested_at": "数据进入 WealthQuant 的时间",
            "decision_time": "Asia/Shanghai 09:15",
            "revision_selection": "known_at 不晚于决策时点的最新 source_hash 版本",
        },
        "execution_semantics": {
            "version": RESEARCH_ENGINE_SEMANTICS_VERSION,
            "history_at_open": "仅包含上一交易日及更早的完整日线",
            "current_data_at_open": (
                "仅开放当日开盘价；high/low/close 映射为 open，成交量与成交额为 0"
            ),
            "pre_open_orders": "当日开盘成交",
            "open_and_handle_orders": "当日开盘成交",
            "close_and_after_orders": "下一交易日开盘成交；回测末日未成交委托不生成成交",
        },
        "research_run_id": research_run.id,
        "job_run_id": job.id,
        "run_type": research_run.run_type,
        "market": research_run.market,
        "universe": research_run.universe,
        "instrument_ids_by_symbol": request.instrument_ids_by_symbol,
        "start_date": research_run.start_date.isoformat(),
        "end_date": research_run.end_date.isoformat(),
        "data_items": research_run.data_items,
        "symbol_coverage": symbol_coverage,
        "data_item_coverage": data_item_coverage,
        "data_dependencies": [
            dependency.model_dump(mode="json") for dependency in request.data_dependencies
        ],
        "data_product_reference": {
            "product_code": "cn_a_daily_bars",
            "snapshot_id": research_run.dataset_snapshot_id,
            "release_id": research_run.dataset_release_id,
            "read_mode": research_run.dataset_read_mode,
            "query": research_run.dataset_query_summary,
        },
        "quality_gate": {
            "status": research_run.quality_status,
            "policy_version": research_run.quality_policy_version,
            "policy_snapshot": research_run.quality_policy_snapshot,
            "findings": research_run.quality_findings,
        },
        "hashes": {
            "input_sha256": research_run.input_hash,
            "code_sha256": research_run.code_hash,
            "dataset_snapshot_sha256": research_run.dataset_snapshot_hash,
            "environment_sha256": research_run.environment_hash,
            "result_sha256": research_run.result_hash,
        },
    }
    captured_at = now_china()
    execution_log = {
        "schema_version": 1,
        "research_run_id": research_run.id,
        "job_run_id": job.id,
        "attempt": job.attempt,
        "status": "succeeded",
        "queue": job.queue,
        "environment_id": settings.research_environment_id,
        "sandbox_backend": settings.research_sandbox_backend,
        "queued_at": job.queued_at.isoformat(),
        "started_at": (job.started_at.isoformat() if job.started_at is not None else None),
        "captured_at": captured_at.isoformat(),
        "phases": [
            "validate_input",
            "prepare_snapshot",
            "run_sandbox",
            "persist_result",
            "persist_artifacts",
        ],
        "stdout": stdout_log,
        "stderr": stderr_log,
    }
    return [
        ArtifactPayload(
            kind="dataset_manifest",
            value=manifest,
            row_count=None,
            metadata={
                "contract": "wealthquant.dataset-manifest.v2",
                "schema_version": 2,
                "dataset_snapshot_hash": research_run.dataset_snapshot_hash,
                "data_product_snapshot_id": research_run.dataset_snapshot_id,
            },
        ),
        ArtifactPayload(
            kind="dataset_snapshot",
            value=snapshot,
            row_count=total_snapshot_rows,
            metadata={
                "contract": "wealthquant.dataset-snapshot.v2",
                "dataset_snapshot_hash": research_run.dataset_snapshot_hash,
            },
        ),
        ArtifactPayload(
            kind="execution_log",
            value=execution_log,
            row_count=None,
            metadata={
                "contract": "wealthquant.execution-log.v1",
                "stdout_characters": len(stdout_log),
                "stderr_characters": len(stderr_log),
            },
        ),
    ]


def encode_artifact(value: object) -> bytes:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return gzip.compress(encoded, compresslevel=6, mtime=0)


def canonical_json_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def get_artifact_for_user(
    db: Session,
    *,
    artifact_id: str,
    owner_user_id: str,
) -> RunArtifact | None:
    return db.scalar(
        select(RunArtifact)
        .join(RunArtifact.research_run)
        .where(
            RunArtifact.id == artifact_id,
            ResearchRun.owner_user_id == owner_user_id,
        )
    )
