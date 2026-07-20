from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.backtesting.contracts import (
    ENGINE_COMPARISON_CONTRACT,
    POINT_IN_TIME_AUDIT_CONTRACT,
    SIGNAL_COMPARISON_CONTRACT,
    TARGET_WEIGHT_CONTRACT,
    VALIDATION_ENGINE_VERSION,
    VECTOR_SCAN_ENGINE,
)
from app.core.time import now_china
from app.jobs.types import JobType
from app.models import (
    JobRun,
    ResearchRun,
    StrategyVersion,
    StrategyVersionPromotion,
)
from app.schemas.backtest import (
    PythonStrategyValidationRead,
    PythonVectorizedParameterScanRead,
)
from app.services.auth import write_audit
from app.services.strategy_signals import (
    StrategyVersionConflictError,
    save_python_strategy_version,
)

VALIDATION_POLICY = "personal-medium-low-frequency-validation-v2"
EXPLORATION_POLICY = "personal-medium-low-frequency-vectorized-scan-v1"


class StrategyPromotionError(ValueError):
    """策略版本缺少可证明的研究验收证据。"""


def promote_strategy_version(
    db: Session,
    *,
    owner_user_id: str,
    validation_run: ResearchRun,
    exploration_run_id: str,
    strategy_code: str,
    strategy_name: str,
    version: str,
    note: str,
) -> StrategyVersionPromotion:
    _require_validation_run(validation_run, owner_user_id=owner_user_id)
    exploration_run = db.scalar(
        select(ResearchRun).where(
            ResearchRun.id == exploration_run_id,
            ResearchRun.owner_user_id == owner_user_id,
        )
    )
    if exploration_run is None:
        raise StrategyPromotionError("未找到当前用户的双路径向量化扫描运行。")
    _require_exploration_run(exploration_run)
    _require_matching_research_inputs(
        validation_run=validation_run,
        exploration_run=exploration_run,
    )

    validation_job = db.get(JobRun, validation_run.job_run_id)
    exploration_job = db.get(JobRun, exploration_run.job_run_id)
    if (
        validation_job is None
        or validation_job.result is None
        or exploration_job is None
        or exploration_job.result is None
    ):
        raise StrategyPromotionError("研究运行缺少可验证的任务输入或完整结果。")
    validation = PythonStrategyValidationRead.model_validate(validation_job.result)
    exploration = PythonVectorizedParameterScanRead.model_validate(exploration_job.result)
    _require_validation_result(validation)
    _require_exploration_result(exploration)

    source_code = str(validation_job.payload.get("code", ""))
    if not source_code:
        raise StrategyPromotionError("策略验收任务没有冻结源码。")
    code_hash = hashlib.sha256(source_code.encode("utf-8")).hexdigest()
    if code_hash != validation_run.code_hash or code_hash != exploration_run.code_hash:
        raise StrategyPromotionError("双路径扫描、样本外验收与待晋级源码哈希不一致。")

    parameters = _recommended_parameters(validation)
    if parameters != exploration.best_parameters:
        raise StrategyPromotionError(
            "样本外稳定参数与双路径扫描已审计参数不同；请用样本外稳定参数重新执行单候选双路径扫描。"
        )
    try:
        strategy = save_python_strategy_version(
            db,
            owner_user_id=owner_user_id,
            code=strategy_code.strip(),
            name=strategy_name.strip(),
            description="由已批准的双路径扫描与样本外验收晋级。",
            version=version.strip(),
            source_code=source_code,
            parameters=parameters,
            data_items=validation.data_items,
        )
    except StrategyVersionConflictError as exc:
        raise StrategyPromotionError(str(exc)) from None
    strategy_version = next(item for item in strategy.versions if item.version == version.strip())
    existing = db.scalar(
        select(StrategyVersionPromotion).where(
            StrategyVersionPromotion.strategy_version_id == strategy_version.id,
            StrategyVersionPromotion.validation_research_run_id == validation_run.id,
            StrategyVersionPromotion.validation_review_version == validation_run.review_version,
        )
    )
    if existing is not None:
        if (
            existing.status == "promoted"
            and existing.exploration_research_run_id == exploration_run.id
            and existing.code_hash == code_hash
        ):
            return existing
        raise StrategyPromotionError("该研究证据代次已经形成不同的策略晋级记录。")

    promoted_at = now_china()
    for active in db.scalars(
        select(StrategyVersionPromotion).where(
            StrategyVersionPromotion.strategy_version_id == strategy_version.id,
            StrategyVersionPromotion.owner_user_id == owner_user_id,
            StrategyVersionPromotion.status == "promoted",
        )
    ):
        active.status = "revoked"
        active.revoked_at = promoted_at
        active.revocation_reason = "新的验证证据代次已经晋级。"

    evidence = {
        "contract": "wealthquant-strategy-version-promotion-v1",
        "strategy": {
            "code": strategy.code,
            "version": strategy_version.version,
            "parameters": parameters,
            "data_items": sorted(validation.data_items),
            "code_hash": code_hash,
        },
        "exploration": {
            "research_run_id": exploration_run.id,
            "review_version": exploration_run.review_version,
            "policy_version": exploration_run.quality_policy_version,
            "result_hash": exploration_run.result_hash,
            "engine": exploration.engine,
            "target_weight_contract": exploration.contract,
            "point_in_time_contract": exploration.point_in_time_audit.contract,
            "signal_comparison_contract": exploration.signal_comparison.contract,
            "order_replay_contract": exploration.order_replay.contract,
        },
        "validation": {
            "research_run_id": validation_run.id,
            "review_version": validation_run.review_version,
            "policy_version": validation_run.quality_policy_version,
            "dataset_snapshot_hash": validation_run.dataset_snapshot_hash,
            "environment_hash": validation_run.environment_hash,
            "result_hash": validation_run.result_hash,
            "validation_contract": VALIDATION_ENGINE_VERSION,
            "engine_comparison_contract": validation.engine_comparison.contract,
            "fold_count": validation.fold_count,
            "cost_multipliers": [str(value) for value in validation.cost_multipliers],
            "parameter_stability": validation.parameter_stability,
        },
        "note": note.strip(),
    }
    promotion = StrategyVersionPromotion(
        owner_user_id=owner_user_id,
        strategy_version_id=strategy_version.id,
        exploration_research_run_id=exploration_run.id,
        validation_research_run_id=validation_run.id,
        validation_review_version=validation_run.review_version,
        status="promoted",
        policy_version=validation_run.quality_policy_version,
        code_hash=code_hash,
        evidence=evidence,
        promoted_at=promoted_at,
        promoted_by_user_id=owner_user_id,
    )
    db.add(promotion)
    strategy_version.health_policy_version = "personal-strategy-health-v1"
    strategy_version.health_checked_at = promoted_at
    if strategy_version.lifecycle_status == "active":
        strategy_version.health_status = "healthy"
        strategy_version.health_findings = []
    else:
        strategy_version.health_status = "blocked"
        strategy_version.health_findings = [
            {
                "code": f"strategy_{strategy_version.lifecycle_status}",
                "severity": "blocking",
                "message": "晋级证据已通过，但策略版本仍需人工恢复为活动状态。",
                "actual": strategy_version.lifecycle_status,
                "threshold": "active",
            }
        ]
    db.flush()
    write_audit(
        db,
        action="strategy.version_promoted",
        entity_type="strategy_version",
        entity_id=strategy_version.id,
        user_id=owner_user_id,
        message="策略版本已绑定双路径扫描与样本外验收证据并完成晋级。",
        details={
            "promotion_id": promotion.id,
            "strategy_code": strategy.code,
            "strategy_version": strategy_version.version,
            "exploration_research_run_id": exploration_run.id,
            "validation_research_run_id": validation_run.id,
            "validation_review_version": validation_run.review_version,
            "policy_version": promotion.policy_version,
            "code_hash": code_hash,
            "note": note.strip(),
        },
    )
    return promotion


def revoke_promotions_for_research_run(
    db: Session,
    *,
    research_run_id: str,
    user_id: str,
    reason: str,
) -> list[StrategyVersionPromotion]:
    promotions = list(
        db.scalars(
            select(StrategyVersionPromotion).where(
                StrategyVersionPromotion.owner_user_id == user_id,
                StrategyVersionPromotion.status == "promoted",
                or_(
                    StrategyVersionPromotion.exploration_research_run_id == research_run_id,
                    StrategyVersionPromotion.validation_research_run_id == research_run_id,
                ),
            )
        )
    )
    revoked_at = now_china()
    for promotion in promotions:
        promotion.status = "revoked"
        promotion.revoked_at = revoked_at
        promotion.revocation_reason = reason
        strategy_version = promotion.strategy_version
        if strategy_version.lifecycle_status != "retired":
            if strategy_version.lifecycle_status != "paused":
                strategy_version.lifecycle_status = "paused"
                strategy_version.lifecycle_version += 1
            strategy_version.lifecycle_reason = reason
            strategy_version.lifecycle_updated_at = revoked_at
            strategy_version.lifecycle_updated_by_user_id = user_id
            strategy_version.is_active = False
        strategy_version.health_status = "blocked"
        strategy_version.health_policy_version = "personal-strategy-health-v1"
        strategy_version.health_findings = [
            {
                "code": "strategy_promotion_revoked",
                "severity": "blocking",
                "message": "研究复核证据已失效，策略版本晋级同步撤销。",
                "actual": "revoked",
                "threshold": "promoted",
            }
        ]
        strategy_version.health_checked_at = revoked_at
        strategy_version.strategy.is_active = any(
            version.is_active
            for version in strategy_version.strategy.versions
            if version.id != strategy_version.id
        )
        write_audit(
            db,
            action="strategy.version_promotion_revoked",
            entity_type="strategy_version",
            entity_id=promotion.strategy_version_id,
            user_id=user_id,
            message="研究复核证据已失效，关联策略版本晋级同步撤销。",
            details={
                "promotion_id": promotion.id,
                "research_run_id": research_run_id,
                "reason": reason,
            },
        )
    db.flush()
    return promotions


def active_strategy_promotion(
    db: Session,
    *,
    owner_user_id: str,
    strategy_version_id: str,
) -> StrategyVersionPromotion | None:
    return db.scalar(
        select(StrategyVersionPromotion)
        .where(
            StrategyVersionPromotion.owner_user_id == owner_user_id,
            StrategyVersionPromotion.strategy_version_id == strategy_version_id,
            StrategyVersionPromotion.status == "promoted",
        )
        .order_by(StrategyVersionPromotion.promoted_at.desc())
    )


def validate_active_strategy_promotion(
    db: Session,
    *,
    owner_user_id: str,
    strategy_version: StrategyVersion,
) -> StrategyVersionPromotion | None:
    if strategy_version.language == "builtin":
        return None
    promotion = active_strategy_promotion(
        db,
        owner_user_id=owner_user_id,
        strategy_version_id=strategy_version.id,
    )
    if promotion is None:
        raise StrategyPromotionError("Python 策略版本尚未通过正式晋级。")
    validation_run = db.get(ResearchRun, promotion.validation_research_run_id)
    exploration_run = db.get(ResearchRun, promotion.exploration_research_run_id)
    if validation_run is None or exploration_run is None:
        raise StrategyPromotionError("策略晋级关联的研究证据已经缺失。")
    _require_validation_run(validation_run, owner_user_id=owner_user_id)
    if exploration_run.owner_user_id != owner_user_id:
        raise StrategyPromotionError("策略晋级关联了其他用户的探索运行。")
    _require_exploration_run(exploration_run)
    if validation_run.review_version != promotion.validation_review_version:
        raise StrategyPromotionError("样本外验收的复核代次已经变化。")
    _require_matching_research_inputs(
        validation_run=validation_run,
        exploration_run=exploration_run,
    )
    validation_job = db.get(JobRun, validation_run.job_run_id)
    exploration_job = db.get(JobRun, exploration_run.job_run_id)
    if (
        validation_job is None
        or validation_job.result is None
        or exploration_job is None
        or exploration_job.result is None
    ):
        raise StrategyPromotionError("策略晋级关联的完整研究结果已经缺失。")
    validation = PythonStrategyValidationRead.model_validate(validation_job.result)
    exploration = PythonVectorizedParameterScanRead.model_validate(exploration_job.result)
    _require_validation_result(validation)
    _require_exploration_result(exploration)
    if strategy_version.source_code is None:
        raise StrategyPromotionError("已晋级 Python 策略版本缺少冻结源码。")
    current_hash = hashlib.sha256(strategy_version.source_code.encode("utf-8")).hexdigest()
    if current_hash != promotion.code_hash:
        raise StrategyPromotionError("策略版本源码与晋级时冻结哈希不一致。")
    for job in (validation_job, exploration_job):
        frozen_source = str(job.payload.get("code", ""))
        if (
            not frozen_source
            or hashlib.sha256(frozen_source.encode("utf-8")).hexdigest() != promotion.code_hash
        ):
            raise StrategyPromotionError("研究任务冻结源码与晋级证据不一致。")
    recommended_parameters = _recommended_parameters(validation)
    if (
        strategy_version.parameters != recommended_parameters
        or recommended_parameters != exploration.best_parameters
    ):
        raise StrategyPromotionError("策略版本参数与双路径验收证据不一致。")
    if sorted(strategy_version.data_items) != sorted(validation.data_items):
        raise StrategyPromotionError("策略版本数据依赖与样本外验收证据不一致。")
    return promotion


def _require_validation_run(
    run: ResearchRun,
    *,
    owner_user_id: str,
) -> None:
    if run.owner_user_id != owner_user_id:
        raise StrategyPromotionError("不能使用其他用户的策略验收运行。")
    if run.run_type != JobType.PYTHON_STRATEGY_VALIDATION.value:
        raise StrategyPromotionError("策略晋级必须绑定 v2 walk-forward 验收运行。")
    if run.status != "completed" or run.review_status != "approved":
        raise StrategyPromotionError("样本外验收必须已完成并通过人工复核。")
    if run.quality_status != "ready" or run.quality_policy_version != VALIDATION_POLICY:
        raise StrategyPromotionError("样本外验收未通过当前 v2 质量政策。")


def _require_exploration_run(run: ResearchRun) -> None:
    if run.run_type != JobType.PYTHON_VECTORIZED_SCAN.value:
        raise StrategyPromotionError("策略晋级必须绑定双路径向量化扫描运行。")
    if run.status != "completed" or run.review_status != "approved":
        raise StrategyPromotionError("双路径向量化扫描必须已完成并通过人工复核。")
    if run.quality_status != "review" or run.quality_policy_version != EXPLORATION_POLICY:
        raise StrategyPromotionError("双路径向量化扫描不符合当前探索质量政策。")


def _require_matching_research_inputs(
    *,
    validation_run: ResearchRun,
    exploration_run: ResearchRun,
) -> None:
    if validation_run.code_hash != exploration_run.code_hash:
        raise StrategyPromotionError("双路径扫描与样本外验收的源码哈希不同。")
    if validation_run.market != exploration_run.market:
        raise StrategyPromotionError("双路径扫描与样本外验收的市场不同。")
    if sorted(validation_run.data_items) != sorted(exploration_run.data_items):
        raise StrategyPromotionError("双路径扫描与样本外验收的数据依赖不同。")
    if sorted(validation_run.universe.get("symbols", [])) != sorted(
        exploration_run.universe.get("symbols", [])
    ):
        raise StrategyPromotionError("双路径扫描与样本外验收的证券范围不同。")


def _require_validation_result(validation: PythonStrategyValidationRead) -> None:
    if validation.acceptance_status != "ready":
        raise StrategyPromotionError("样本外验收结果没有通过。")
    if validation.engine_comparison.status != "passed":
        raise StrategyPromotionError("样本外验收的双引擎订单重放没有通过。")
    if validation.engine_comparison.contract != ENGINE_COMPARISON_CONTRACT:
        raise StrategyPromotionError("样本外验收使用了不支持的引擎比较契约。")


def _require_exploration_result(
    exploration: PythonVectorizedParameterScanRead,
) -> None:
    if exploration.engine != VECTOR_SCAN_ENGINE:
        raise StrategyPromotionError("双路径扫描使用了不支持的 vectorbt 引擎。")
    if exploration.contract != TARGET_WEIGHT_CONTRACT:
        raise StrategyPromotionError("双路径扫描使用了不支持的目标权重契约。")
    if exploration.contract_status != "passed":
        raise StrategyPromotionError("双路径扫描契约没有通过。")
    if exploration.point_in_time_audit.contract != POINT_IN_TIME_AUDIT_CONTRACT:
        raise StrategyPromotionError("双路径扫描缺少当前 point-in-time 审计契约。")
    if exploration.point_in_time_audit.status != "passed":
        raise StrategyPromotionError("双路径扫描的 point-in-time 审计没有通过。")
    if exploration.signal_comparison.contract != SIGNAL_COMPARISON_CONTRACT:
        raise StrategyPromotionError("双路径扫描缺少当前信号比较契约。")
    if exploration.signal_comparison.status != "passed":
        raise StrategyPromotionError("双路径扫描的信号比较没有通过。")
    if exploration.order_replay.contract != ENGINE_COMPARISON_CONTRACT:
        raise StrategyPromotionError("双路径扫描缺少当前订单重放契约。")
    if exploration.order_replay.status != "passed":
        raise StrategyPromotionError("双路径扫描的订单重放没有通过。")


def _recommended_parameters(
    validation: PythonStrategyValidationRead,
) -> dict[str, Any]:
    parameters = dict(validation.parameters)
    details = validation.parameter_stability.get("parameters", [])
    if not isinstance(details, list):
        raise StrategyPromotionError("样本外验收缺少参数稳定性明细。")
    for detail in details:
        if not isinstance(detail, dict):
            raise StrategyPromotionError("样本外验收参数稳定性明细格式无效。")
        name = detail.get("parameter")
        if not isinstance(name, str) or not name:
            raise StrategyPromotionError("样本外验收参数稳定性明细缺少参数名。")
        parameters[name] = detail.get("mode")
    return parameters
