from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.time import now_china
from app.models import (
    JobRun,
    ResearchRun,
    Strategy,
    StrategyHealthCheck,
    StrategyHealthScanRun,
    StrategyVersion,
)
from app.schemas.backtest import PythonStrategyValidationRead
from app.services.auth import write_audit
from app.services.strategy_promotions import (
    StrategyPromotionError,
    validate_active_strategy_promotion,
)

HEALTH_POLICY_VERSION = "personal-strategy-health-v1"
HEALTH_ATTENTION_DAYS = 90
HEALTH_BLOCKING_DAYS = 180
LIFECYCLE_STATUSES = {"active", "paused", "retired"}


class StrategyLifecycleError(ValueError):
    """策略版本生命周期或健康状态不允许当前操作。"""


class StrategyLifecycleConflictError(StrategyLifecycleError):
    """策略版本生命周期已被其他操作更新。"""


def get_owned_strategy_version(
    db: Session,
    *,
    owner_user_id: str,
    strategy_id: str,
    strategy_version_id: str,
) -> StrategyVersion:
    version = db.scalar(
        select(StrategyVersion)
        .join(Strategy)
        .options(
            selectinload(StrategyVersion.strategy),
            selectinload(StrategyVersion.promotions),
        )
        .where(
            StrategyVersion.id == strategy_version_id,
            StrategyVersion.strategy_id == strategy_id,
            Strategy.owner_user_id == owner_user_id,
        )
    )
    if version is None:
        raise StrategyLifecycleError("未找到当前用户的策略版本。")
    return version


def evaluate_strategy_version_health(
    db: Session,
    *,
    owner_user_id: str,
    strategy_version: StrategyVersion,
    include_lifecycle: bool = True,
    checked_on: date | None = None,
    trigger: str = "system",
    scan_run_id: str | None = None,
    record_history: bool = True,
) -> StrategyVersion:
    checked_at = now_china()
    effective_checked_on = checked_on or checked_at.date()
    lifecycle_status_before = strategy_version.lifecycle_status
    findings: list[dict[str, object]] = []
    if include_lifecycle and strategy_version.lifecycle_status != "active":
        findings.append(
            {
                "code": f"strategy_{strategy_version.lifecycle_status}",
                "severity": "blocking",
                "message": (
                    "策略版本已暂停，不能进入新的交易准入。"
                    if strategy_version.lifecycle_status == "paused"
                    else "策略版本已退役，生命周期不可恢复。"
                ),
                "actual": strategy_version.lifecycle_status,
                "threshold": "active",
            }
        )
    elif strategy_version.language == "builtin":
        findings = []
    else:
        try:
            promotion = validate_active_strategy_promotion(
                db,
                owner_user_id=owner_user_id,
                strategy_version=strategy_version,
            )
        except StrategyPromotionError as exc:
            findings.append(
                {
                    "code": "strategy_promotion_invalid",
                    "severity": "blocking",
                    "message": str(exc),
                    "actual": "invalid",
                    "threshold": "promoted",
                }
            )
        else:
            if promotion is None:
                findings.append(
                    {
                        "code": "strategy_promotion_missing",
                        "severity": "blocking",
                        "message": "Python 策略版本缺少正式晋级证据。",
                        "actual": "missing",
                        "threshold": "promoted",
                    }
                )
            else:
                validation_run = db.get(
                    ResearchRun,
                    promotion.validation_research_run_id,
                )
                validation_job = (
                    db.get(JobRun, validation_run.job_run_id)
                    if validation_run is not None
                    else None
                )
                if (
                    validation_run is None
                    or validation_job is None
                    or validation_job.result is None
                ):
                    findings.append(
                        {
                            "code": "strategy_validation_evidence_missing",
                            "severity": "blocking",
                            "message": "策略健康检查缺少完整样本外验收结果。",
                            "actual": "missing",
                            "threshold": "available",
                        }
                    )
                else:
                    validation = PythonStrategyValidationRead.model_validate(validation_job.result)
                    stale_days = max(
                        0,
                        (effective_checked_on - validation_run.end_date).days,
                    )
                    if stale_days > HEALTH_BLOCKING_DAYS:
                        findings.append(
                            {
                                "code": "strategy_validation_expired",
                                "severity": "blocking",
                                "message": ("样本外验收已超过 180 天，必须使用最新数据重新验证。"),
                                "actual": stale_days,
                                "threshold": HEALTH_BLOCKING_DAYS,
                            }
                        )
                    elif stale_days > HEALTH_ATTENTION_DAYS:
                        findings.append(
                            {
                                "code": "strategy_validation_aging",
                                "severity": "warning",
                                "message": (
                                    "样本外验收已超过 90 天，建议在下一次交易准入前重新验证。"
                                ),
                                "actual": stale_days,
                                "threshold": HEALTH_ATTENTION_DAYS,
                            }
                        )
                    unavailable_dependencies = sorted(
                        dependency.data_item_code
                        for dependency in validation.data_dependencies
                        if dependency.status != "ready"
                    )
                    if unavailable_dependencies:
                        findings.append(
                            {
                                "code": "strategy_data_dependency_unavailable",
                                "severity": "blocking",
                                "message": (
                                    "策略验收依赖的数据项当前不可用："
                                    + "、".join(unavailable_dependencies)
                                ),
                                "actual": unavailable_dependencies,
                                "threshold": "all_ready",
                            }
                        )

    status = (
        "blocked"
        if any(item["severity"] == "blocking" for item in findings)
        else "attention"
        if findings
        else "healthy"
    )
    previous_status = strategy_version.health_status
    previous_findings = strategy_version.health_findings
    strategy_version.health_status = status
    strategy_version.health_policy_version = HEALTH_POLICY_VERSION
    strategy_version.health_findings = findings
    strategy_version.health_checked_at = checked_at
    db.flush()
    if record_history:
        existing_check = (
            db.scalar(
                select(StrategyHealthCheck).where(
                    StrategyHealthCheck.scan_run_id == scan_run_id,
                    StrategyHealthCheck.strategy_version_id == strategy_version.id,
                )
            )
            if scan_run_id is not None
            else None
        )
        if existing_check is None:
            db.add(
                StrategyHealthCheck(
                    scan_run_id=scan_run_id,
                    owner_user_id=owner_user_id,
                    strategy_version_id=strategy_version.id,
                    policy_version=HEALTH_POLICY_VERSION,
                    trigger=trigger,
                    status=status,
                    findings=findings,
                    lifecycle_status_before=lifecycle_status_before,
                    lifecycle_status_after=strategy_version.lifecycle_status,
                    lifecycle_version=strategy_version.lifecycle_version,
                    auto_action=("review_required" if status == "attention" else "none"),
                    checked_on=effective_checked_on,
                    checked_at=checked_at,
                )
            )
            db.flush()
    if previous_status != status or previous_findings != findings:
        write_audit(
            db,
            action="strategy.version_health_changed",
            entity_type="strategy_version",
            entity_id=strategy_version.id,
            user_id=owner_user_id,
            message=f"策略版本健康状态更新为 {status}。",
            details={
                "previous_status": previous_status,
                "health_status": status,
                "policy_version": HEALTH_POLICY_VERSION,
                "findings": findings,
            },
        )
    return strategy_version


def list_strategy_version_health_checks(
    db: Session,
    *,
    owner_user_id: str,
    strategy_version_id: str,
    limit: int,
    offset: int,
) -> list[StrategyHealthCheck]:
    return list(
        db.scalars(
            select(StrategyHealthCheck)
            .where(
                StrategyHealthCheck.owner_user_id == owner_user_id,
                StrategyHealthCheck.strategy_version_id == strategy_version_id,
            )
            .order_by(
                StrategyHealthCheck.checked_at.desc(),
                StrategyHealthCheck.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
    )


def run_scheduled_strategy_health_scan(
    db: Session,
    *,
    scheduled_for: date,
) -> StrategyHealthScanRun:
    scan_run = db.scalar(
        select(StrategyHealthScanRun).where(
            StrategyHealthScanRun.policy_version == HEALTH_POLICY_VERSION,
            StrategyHealthScanRun.scheduled_for == scheduled_for,
        )
    )
    if scan_run is not None and scan_run.status == "completed":
        return scan_run
    if scan_run is None:
        try:
            with db.begin_nested():
                scan_run = StrategyHealthScanRun(
                    policy_version=HEALTH_POLICY_VERSION,
                    scheduled_for=scheduled_for,
                    status="running",
                )
                db.add(scan_run)
                db.flush()
        except IntegrityError:
            scan_run = db.scalar(
                select(StrategyHealthScanRun).where(
                    StrategyHealthScanRun.policy_version == HEALTH_POLICY_VERSION,
                    StrategyHealthScanRun.scheduled_for == scheduled_for,
                )
            )
            if scan_run is None:
                raise
            if scan_run.status == "completed":
                return scan_run
    else:
        scan_run.status = "running"
        scan_run.started_at = now_china()
        scan_run.finished_at = None
        scan_run.error_message = None
        scan_run.scanned_count = 0
        scan_run.healthy_count = 0
        scan_run.attention_count = 0
        scan_run.blocked_count = 0
        scan_run.auto_paused_count = 0

    checked_version_ids = set(
        db.scalars(
            select(StrategyHealthCheck.strategy_version_id).where(
                StrategyHealthCheck.scan_run_id == scan_run.id
            )
        )
    )
    versions = list(
        db.scalars(
            select(StrategyVersion)
            .join(Strategy)
            .options(
                selectinload(StrategyVersion.strategy).selectinload(Strategy.versions),
                selectinload(StrategyVersion.promotions),
            )
            .where(
                Strategy.owner_user_id.is_not(None),
                StrategyVersion.language == "python",
                StrategyVersion.lifecycle_status == "active",
                StrategyVersion.is_active.is_(True),
            )
            .order_by(StrategyVersion.id)
        )
    )
    for strategy_version in versions:
        if strategy_version.id in checked_version_ids:
            continue
        owner_user_id = strategy_version.strategy.owner_user_id
        if owner_user_id is None:
            continue
        evaluate_strategy_version_health(
            db,
            owner_user_id=owner_user_id,
            strategy_version=strategy_version,
            checked_on=scheduled_for,
            trigger="scheduled",
            scan_run_id=scan_run.id,
        )
        if strategy_version.health_status == "blocked":
            _auto_pause_blocked_strategy_version(
                db,
                strategy_version=strategy_version,
                scan_run_id=scan_run.id,
            )

    checks = list(
        db.scalars(
            select(StrategyHealthCheck).where(StrategyHealthCheck.scan_run_id == scan_run.id)
        )
    )
    scan_run.scanned_count = len(checks)
    scan_run.healthy_count = sum(check.status == "healthy" for check in checks)
    scan_run.attention_count = sum(check.status == "attention" for check in checks)
    scan_run.blocked_count = sum(check.status == "blocked" for check in checks)
    scan_run.auto_paused_count = sum(check.auto_action == "paused" for check in checks)
    scan_run.status = "completed"
    scan_run.finished_at = now_china()
    db.flush()
    return scan_run


def _auto_pause_blocked_strategy_version(
    db: Session,
    *,
    strategy_version: StrategyVersion,
    scan_run_id: str,
) -> None:
    if strategy_version.lifecycle_status != "active":
        return
    changed_at = now_china()
    previous_status = strategy_version.lifecycle_status
    strategy_version.lifecycle_status = "paused"
    strategy_version.lifecycle_version += 1
    strategy_version.lifecycle_reason = (
        "定时健康检查发现阻断项，系统已暂停新的研究与交易准入；修复后需人工复核并恢复。"
    )
    strategy_version.lifecycle_updated_at = changed_at
    strategy_version.lifecycle_updated_by_user_id = None
    strategy_version.is_active = False
    strategy_version.strategy.is_active = any(
        version.is_active for version in strategy_version.strategy.versions
    )
    check = db.scalar(
        select(StrategyHealthCheck).where(
            StrategyHealthCheck.scan_run_id == scan_run_id,
            StrategyHealthCheck.strategy_version_id == strategy_version.id,
        )
    )
    if check is not None:
        check.lifecycle_status_after = "paused"
        check.lifecycle_version = strategy_version.lifecycle_version
        check.auto_action = "paused"
    db.flush()
    write_audit(
        db,
        action="strategy.version_auto_paused",
        entity_type="strategy_version",
        entity_id=strategy_version.id,
        user_id=None,
        message="策略版本因定时健康检查阻断被系统自动暂停。",
        details={
            "actor_type": "system",
            "owner_user_id": strategy_version.strategy.owner_user_id,
            "scan_run_id": scan_run_id,
            "from_status": previous_status,
            "to_status": "paused",
            "lifecycle_version": strategy_version.lifecycle_version,
            "health_status": strategy_version.health_status,
            "findings": strategy_version.health_findings,
            "manual_resume_required": True,
        },
    )


def transition_strategy_version(
    db: Session,
    *,
    owner_user_id: str,
    strategy_version: StrategyVersion,
    target_status: str,
    reason: str,
    expected_version: int,
) -> StrategyVersion:
    target = target_status.strip().lower()
    if target not in LIFECYCLE_STATUSES:
        raise StrategyLifecycleError("不支持的策略生命周期状态。")
    if strategy_version.lifecycle_version != expected_version:
        raise StrategyLifecycleConflictError("策略版本生命周期已变化，请刷新后重新操作。")
    current = strategy_version.lifecycle_status
    if current == target:
        return strategy_version
    if current == "retired":
        raise StrategyLifecycleError("退役策略版本不能恢复或暂停。")
    if target == "active":
        evaluate_strategy_version_health(
            db,
            owner_user_id=owner_user_id,
            strategy_version=strategy_version,
            include_lifecycle=False,
            trigger="lifecycle_resume_precheck",
            record_history=False,
        )
        if strategy_version.health_status != "healthy":
            raise StrategyLifecycleError("策略健康检查未达到 healthy，不能恢复为活动状态。")

    changed_at = now_china()
    if target == "active":
        for other in strategy_version.strategy.versions:
            if other.id == strategy_version.id or other.lifecycle_status != "active":
                continue
            other.lifecycle_status = "paused"
            other.lifecycle_version += 1
            other.lifecycle_reason = f"策略版本 {strategy_version.version} 已恢复为当前活动版本。"
            other.lifecycle_updated_at = changed_at
            other.lifecycle_updated_by_user_id = owner_user_id
            other.is_active = False
            other.health_status = "blocked"
            other.health_policy_version = HEALTH_POLICY_VERSION
            other.health_findings = [
                {
                    "code": "strategy_superseded",
                    "severity": "blocking",
                    "message": other.lifecycle_reason,
                    "actual": "paused",
                    "threshold": "active",
                }
            ]
            other.health_checked_at = changed_at

    strategy_version.lifecycle_status = target
    strategy_version.lifecycle_version += 1
    strategy_version.lifecycle_reason = reason.strip()
    strategy_version.lifecycle_updated_at = changed_at
    strategy_version.lifecycle_updated_by_user_id = owner_user_id
    strategy_version.is_active = target == "active"
    strategy_version.strategy.is_active = any(
        version.is_active for version in strategy_version.strategy.versions
    )
    if target == "active":
        evaluate_strategy_version_health(
            db,
            owner_user_id=owner_user_id,
            strategy_version=strategy_version,
            trigger="lifecycle_resume",
        )
    else:
        strategy_version.health_status = "blocked"
        strategy_version.health_policy_version = HEALTH_POLICY_VERSION
        strategy_version.health_findings = [
            {
                "code": f"strategy_{target}",
                "severity": "blocking",
                "message": (
                    "策略版本已暂停，恢复前必须重新执行健康检查。"
                    if target == "paused"
                    else "策略版本已退役，生命周期不可恢复。"
                ),
                "actual": target,
                "threshold": "active",
            }
        ]
        strategy_version.health_checked_at = changed_at
    db.flush()
    write_audit(
        db,
        action=f"strategy.version_{target}",
        entity_type="strategy_version",
        entity_id=strategy_version.id,
        user_id=owner_user_id,
        message=f"策略版本生命周期从 {current} 更新为 {target}。",
        details={
            "strategy_id": strategy_version.strategy_id,
            "from_status": current,
            "to_status": target,
            "lifecycle_version": strategy_version.lifecycle_version,
            "reason": reason.strip(),
        },
    )
    return strategy_version
