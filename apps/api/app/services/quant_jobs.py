"""WealthQuant 原生长任务的 WealthOS 生命周期编排。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, cast

from billiard.exceptions import SoftTimeLimitExceeded
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.application.quant_gateway import (
    QuantBacktestRequest,
    QuantBacktestSpec,
    QuantDataBuildRequest,
    QuantGateway,
    QuantGatewayDependencyError,
    QuantGatewayError,
    QuantGatewayIncompatibleError,
    QuantMarketBar,
    QuantModelTrainingRequest,
    QuantOrderIntent,
    QuantQlibWorkflowRequest,
    QuantSnapshotIdentity,
)
from app.jobs.types import NATIVE_QUANT_JOB_TYPES, JobStatus, JobType
from app.models.job import JobRun
from app.services.jobs import claim_job, complete_job, fail_job, update_job_progress


def execute_quant_job(
    db: Session,
    job_id: str,
    *,
    gateway: QuantGateway,
) -> JobRun | None:
    """执行可恢复的原生量化任务；重试复用 WQ 内容身份，不创建第二套事实。"""

    job = claim_job(db, job_id, step_name="wealth_quant_execute")
    if job is None:
        db.commit()
        return None
    if JobType(job.job_type) not in NATIVE_QUANT_JOB_TYPES:
        raise ValueError(f"不支持的 WealthQuant 原生任务类型：{job.job_type}")
    db.commit()
    db.refresh(job)
    claimed_attempt = job.attempt

    try:
        update_job_progress(db, job, progress=10, current_step="validate_quant_contract")
        db.commit()
        db.refresh(job)
        if job.status == JobStatus.CANCELLED.value:
            return job

        update_job_progress(db, job, progress=25, current_step="execute_wealth_quant")
        db.commit()
        result, domain_run_id, checkpoint = _run(job, gateway)

        db.refresh(job)
        if job.status != JobStatus.RUNNING.value or job.attempt != claimed_attempt:
            return job
        update_job_progress(db, job, progress=90, current_step="commit_quant_result")
        payload = cast(dict[str, Any], _json_value(result))
        payload["checkpoint"] = checkpoint
        payload["attempt"] = claimed_attempt
        complete_job(db, job, result=payload, domain_run_id=domain_run_id)
        db.commit()
        db.refresh(job)
        return job
    except (SoftTimeLimitExceeded, SQLAlchemyError):
        db.rollback()
        raise
    except QuantGatewayDependencyError as error:
        return _fail(db, job_id, "wealth_quant_dependency_unavailable", str(error))
    except QuantGatewayIncompatibleError as error:
        return _fail(db, job_id, "wealth_quant_incompatible", str(error))
    except QuantGatewayError as error:
        return _fail(db, job_id, "wealth_quant_execution_failed", str(error))
    except (TypeError, ValueError) as error:
        return _fail(db, job_id, "invalid_quant_input", str(error))
    except Exception as error:
        return _fail(
            db,
            job_id,
            "wealth_quant_worker_failed",
            str(error) or "WealthQuant Worker 执行失败。",
        )


def validate_quant_job_payload(job_type: JobType, payload: Mapping[str, object]) -> None:
    """在入队前验证平台包络；深层领域契约仍由 WealthQuant 权威校验。"""

    if job_type is JobType.QUANT_DATA_BUILD:
        _mapping(payload, "snapshot_write")
        return
    if job_type is JobType.QUANT_MODEL_TRAIN:
        _mapping(payload, "training")
        _optional_string(payload, "model_id")
        _optional_string(payload, "model_version")
        _boolean(payload, "register_candidate", default=True)
        return
    if job_type is JobType.QUANT_QLIB_WORKFLOW:
        _mapping(payload, "dataset")
        _mapping(payload, "workflow")
        _datetime(payload, "created_at")
        return
    if job_type is JobType.QUANT_BACKTEST:
        _backtest_request(_mapping(payload, "backtest"))
        return
    raise ValueError(f"不支持的 WealthQuant 原生任务类型：{job_type.value}")


def _run(
    job: JobRun,
    gateway: QuantGateway,
) -> tuple[object, str | None, dict[str, object]]:
    job_type = JobType(job.job_type)
    payload = cast(Mapping[str, object], job.payload)
    if job_type is JobType.QUANT_DATA_BUILD:
        data_result = gateway.build_data_snapshot(
            QuantDataBuildRequest(snapshot_write=_mapping(payload, "snapshot_write"))
        )
        identity = data_result.snapshot.identity
        return (
            data_result,
            identity.snapshot_id,
            {
                "kind": "snapshot_manifest",
                "identity": identity.snapshot_id,
                "content_hash": identity.manifest_hash,
            },
        )
    if job_type is JobType.QUANT_MODEL_TRAIN:
        register_candidate = payload.get("register_candidate", True)
        if not isinstance(register_candidate, bool):
            raise TypeError("register_candidate 必须是 bool。")
        model_result = gateway.train_model(
            QuantModelTrainingRequest(
                training=_mapping(payload, "training"),
                model_id=_optional_string(payload, "model_id"),
                model_version=_optional_string(payload, "model_version"),
                register_candidate=register_candidate,
            )
        )
        return (
            model_result,
            model_result.run.run_id,
            {
                "kind": "research_run",
                "identity": model_result.run.run_id,
                "content_hash": model_result.run.run_hash,
            },
        )
    if job_type is JobType.QUANT_QLIB_WORKFLOW:
        created_at = _datetime(payload, "created_at")
        qlib_result = gateway.run_qlib_workflow(
            QuantQlibWorkflowRequest(
                dataset=_mapping(payload, "dataset"),
                workflow=_mapping(payload, "workflow"),
                created_at=created_at,
            )
        )
        return (
            qlib_result,
            None,
            {
                "kind": "artifact",
                "identity": qlib_result.artifact.artifact_hash,
                "content_hash": qlib_result.artifact.manifest_hash,
            },
        )
    if job_type is JobType.QUANT_BACKTEST:
        backtest_request = _backtest_request(_mapping(payload, "backtest"))
        backtest_result = gateway.run_backtest(backtest_request)
        return (
            backtest_result,
            backtest_request.spec.backtest_id,
            {
                "kind": "backtest_result",
                "identity": backtest_request.spec.backtest_id,
                "content_hash": backtest_result.result_hash,
            },
        )
    raise ValueError(f"不支持的 WealthQuant 原生任务类型：{job.job_type}")


def _fail(db: Session, job_id: str, code: str, message: str) -> JobRun:
    db.rollback()
    job = db.get(JobRun, job_id)
    if job is None:
        raise LookupError(job_id)
    fail_job(db, job, error_code=code, error_message=message)
    db.commit()
    return job


def _mapping(value: Mapping[str, object], name: str) -> Mapping[str, object]:
    item = value.get(name)
    if not isinstance(item, Mapping):
        raise TypeError(f"{name} 必须是 object。")
    return cast(Mapping[str, object], item)


def _optional_string(value: Mapping[str, object], name: str) -> str | None:
    item = value.get(name)
    if item is not None and not isinstance(item, str):
        raise TypeError(f"{name} 必须是字符串或 null。")
    return item


def _required_string(value: Mapping[str, object], name: str) -> str:
    item = _optional_string(value, name)
    if item is None:
        raise TypeError(f"{name} 必须是字符串。")
    return item


def _datetime(value: Mapping[str, object], name: str) -> datetime:
    item = value.get(name)
    if not isinstance(item, str):
        raise TypeError(f"{name} 必须是 ISO 8601 字符串。")
    return datetime.fromisoformat(item.replace("Z", "+00:00"))


def _date(value: Mapping[str, object], name: str) -> date:
    item = value.get(name)
    if not isinstance(item, str):
        raise TypeError(f"{name} 必须是 ISO 8601 日期字符串。")
    return datetime.fromisoformat(item).date()


def _decimal(value: Mapping[str, object], name: str) -> Decimal:
    item = value.get(name)
    if isinstance(item, bool) or not isinstance(item, (int, float, str, Decimal)):
        raise TypeError(f"{name} 必须是十进制数值或字符串。")
    return Decimal(str(item))


def _integer(value: Mapping[str, object], name: str, *, default: int | None = None) -> int:
    item = value.get(name, default)
    if isinstance(item, bool) or not isinstance(item, int):
        raise TypeError(f"{name} 必须是整数。")
    return item


def _boolean(value: Mapping[str, object], name: str, *, default: bool = False) -> bool:
    item = value.get(name, default)
    if not isinstance(item, bool):
        raise TypeError(f"{name} 必须是 bool。")
    return item


def _mapping_sequence(value: object, name: str) -> tuple[Mapping[str, object], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise TypeError(f"{name} 必须是 object 数组。")
    if any(not isinstance(item, Mapping) for item in value):
        raise TypeError(f"{name} 必须只包含 object。")
    return tuple(cast(Mapping[str, object], item) for item in value)


def _backtest_request(value: Mapping[str, object]) -> QuantBacktestRequest:
    spec = _mapping(value, "spec")
    dataset = _mapping(spec, "dataset")
    backtest_id = _optional_string(spec, "backtest_id")
    strategy_name = _optional_string(spec, "strategy_name")
    strategy_version = _optional_string(spec, "strategy_version")
    if None in (backtest_id, strategy_name, strategy_version):
        raise TypeError("backtest spec 的标识与策略字段不能为空。")
    bars = tuple(
        QuantMarketBar(
            instrument_id=_required_string(item, "instrument_id"),
            trade_date=_date(item, "trade_date"),
            open=_decimal(item, "open"),
            close=_decimal(item, "close"),
            volume=_integer(item, "volume"),
            suspended=_boolean(item, "suspended"),
            upper_limit=(
                None if item.get("upper_limit") is None else _decimal(item, "upper_limit")
            ),
            lower_limit=(
                None if item.get("lower_limit") is None else _decimal(item, "lower_limit")
            ),
            split_factor=_decimal(item, "split_factor") if "split_factor" in item else Decimal("1"),
            cash_dividend=(
                _decimal(item, "cash_dividend") if "cash_dividend" in item else Decimal("0")
            ),
        )
        for item in _mapping_sequence(value.get("bars"), "backtest.bars")
    )
    orders = tuple(
        QuantOrderIntent(
            order_id=_required_string(item, "order_id"),
            signal_id=_required_string(item, "signal_id"),
            instrument_id=_required_string(item, "instrument_id"),
            side=_required_string(item, "side"),
            quantity=_integer(item, "quantity"),
            generated_on=_date(item, "generated_on"),
            execute_on=_date(item, "execute_on"),
        )
        for item in _mapping_sequence(value.get("orders", ()), "backtest.orders")
    )
    return QuantBacktestRequest(
        spec=QuantBacktestSpec(
            backtest_id=cast(str, backtest_id),
            dataset=QuantSnapshotIdentity(
                snapshot_id=_required_string(dataset, "snapshot_id"),
                asset_key=_required_string(dataset, "asset_key"),
                layer=_required_string(dataset, "layer"),
                contract_version=_integer(dataset, "contract_version"),
                contract_hash=_required_string(dataset, "contract_hash"),
                manifest_hash=_required_string(dataset, "manifest_hash"),
            ),
            strategy_name=cast(str, strategy_name),
            strategy_version=cast(str, strategy_version),
            start_date=_date(spec, "start_date"),
            end_date=_date(spec, "end_date"),
            initial_cash=_decimal(spec, "initial_cash"),
            seed=_integer(spec, "seed", default=0),
        ),
        bars=bars,
        orders=orders,
    )


def _json_value(value: object) -> object:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _json_value(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return [_json_value(item) for item in value]
    raise TypeError(f"任务结果包含不能 JSON 序列化的类型：{type(value).__name__}。")
