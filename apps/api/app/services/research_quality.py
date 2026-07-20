from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from app.jobs.types import JobType
from app.models import JobRun
from app.schemas.backtest import (
    PythonBacktestParameterScanRead,
    PythonBacktestRunRead,
    PythonStrategyValidationRead,
    PythonVectorizedParameterScanRead,
    QlibWorkflowRead,
)


@dataclass(frozen=True)
class ResearchAcceptancePolicy:
    policy_id: str
    minimum_observations: int
    minimum_trades: int
    maximum_drawdown: Decimal
    maximum_average_daily_turnover: Decimal

    def snapshot(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "profile": "personal_medium_low_frequency",
            "rules": {
                "data_dependencies_ready": {
                    "severity": "blocking",
                },
                "minimum_observations": {
                    "threshold": self.minimum_observations,
                    "severity": "warning",
                },
                "minimum_trades": {
                    "threshold": self.minimum_trades,
                    "severity": "blocking",
                },
                "maximum_drawdown": {
                    "threshold": str(self.maximum_drawdown),
                    "severity": "warning",
                },
                "maximum_average_daily_turnover": {
                    "threshold": str(self.maximum_average_daily_turnover),
                    "severity": "warning",
                },
            },
            "approval_allowed_statuses": ["ready", "review"],
        }


@dataclass(frozen=True)
class ResearchQualityGate:
    status: str
    findings: list[dict[str, Any]]
    policy_version: str
    policy_snapshot: dict[str, Any]


PERSONAL_MEDIUM_LOW_FREQUENCY_V1 = ResearchAcceptancePolicy(
    policy_id="personal-medium-low-frequency-v1",
    minimum_observations=252,
    minimum_trades=1,
    maximum_drawdown=Decimal("0.35"),
    maximum_average_daily_turnover=Decimal("0.50"),
)


def evaluate_research_quality(
    job: JobRun,
    result: dict[str, object],
    *,
    policy: ResearchAcceptancePolicy = PERSONAL_MEDIUM_LOW_FREQUENCY_V1,
) -> ResearchQualityGate:
    if job.job_type == JobType.QLIB_WORKFLOW.value:
        workflow = QlibWorkflowRead.model_validate(result)
        findings = [dict(item) for item in workflow.findings]
        status = (
            "blocked"
            if any(finding.get("severity") == "blocking" for finding in findings)
            else "review"
        )
        return ResearchQualityGate(
            status=status,
            findings=findings,
            policy_version="personal-medium-low-frequency-qlib-native-v1",
            policy_snapshot={
                "policy_id": "personal-medium-low-frequency-qlib-native-v1",
                "profile": "personal_medium_low_frequency",
                "contract": workflow.contract,
                "engine": workflow.engine,
                "rules": {
                    "wealthquant_frozen_dataset_required": True,
                    "disjoint_train_valid_test_required": True,
                    "purge_sessions_at_least_label_horizon": True,
                    "system_label_overwrite_required": True,
                    "minimum_train_rows": 500,
                    "minimum_valid_rows": 100,
                    "minimum_test_rows": 100,
                    "promotion_eligible": False,
                },
                "approval_allowed_statuses": ["review"],
                "required_follow_up": ("factor_model_review_or_walk_forward_strategy_validation"),
            },
        )
    if job.job_type == JobType.PYTHON_VECTORIZED_SCAN.value:
        scan = PythonVectorizedParameterScanRead.model_validate(result)
        findings = [
            *evaluate_data_dependencies(
                [dependency.model_dump(mode="json") for dependency in scan.data_dependencies]
            ),
            *scan.findings,
        ]
        status = (
            "blocked"
            if any(finding["severity"] == "blocking" for finding in findings)
            else "review"
        )
        return ResearchQualityGate(
            status=status,
            findings=findings,
            policy_version="personal-medium-low-frequency-vectorized-scan-v1",
            policy_snapshot={
                "policy_id": "personal-medium-low-frequency-vectorized-scan-v1",
                "profile": "personal_medium_low_frequency",
                "engine": scan.engine,
                "contract": scan.contract,
                "rules": {
                    "data_dependencies_ready": True,
                    "point_in_time_audit": {
                        "required_status": "passed",
                        "contract": scan.point_in_time_audit.contract,
                        "tolerance": str(scan.point_in_time_audit.tolerance),
                    },
                    "event_signal_comparison": {
                        "required_status": "passed",
                        "contract": scan.signal_comparison.contract,
                        "tolerance": str(scan.signal_comparison.tolerance),
                    },
                    "canonical_order_replay": {
                        "required_status": "passed",
                        "contract": scan.order_replay.contract,
                        "tolerances": scan.order_replay.tolerances,
                    },
                    "promotion_eligible": False,
                },
                "approval_allowed_statuses": ["review"],
                "required_follow_up": "walk_forward_out_of_sample_validation",
            },
        )
    if job.job_type == JobType.PYTHON_STRATEGY_VALIDATION.value:
        validation = PythonStrategyValidationRead.model_validate(result)
        findings = [
            *evaluate_data_dependencies(
                [dependency.model_dump(mode="json") for dependency in validation.data_dependencies]
            ),
            *validation.findings,
        ]
        status = (
            "blocked" if any(finding["severity"] == "blocking" for finding in findings) else "ready"
        )
        return ResearchQualityGate(
            status=status,
            findings=findings,
            policy_version="personal-medium-low-frequency-validation-v2",
            policy_snapshot={
                "policy_id": "personal-medium-low-frequency-validation-v2",
                "profile": "personal_medium_low_frequency",
                "validation_engine": validation.engine,
                "rules": {
                    "minimum_oos_folds": validation.minimum_folds,
                    "positive_oos_return": True,
                    "positive_oos_excess_return": True,
                    "maximum_oos_drawdown": "0.35",
                    "minimum_parameter_stability": "0.50",
                    "minimum_cost_multiplier": str(max(validation.cost_multipliers)),
                    "positive_highest_cost_return": True,
                    "dual_engine_consistency": {
                        "required_status": "passed",
                        "contract": validation.engine_comparison.contract,
                        "candidate_engine": validation.engine_comparison.candidate_engine,
                        "tolerances": validation.engine_comparison.tolerances,
                    },
                },
                "portfolio_reset_each_fold": True,
                "approval_allowed_statuses": ["ready"],
            },
        )
    run, dependencies = extract_run_and_dependencies(job, result)
    findings = [
        *evaluate_data_dependencies(dependencies),
        *evaluate_run_statistics(run, policy),
    ]
    severities = {str(finding["severity"]) for finding in findings}
    if "blocking" in severities:
        status = "blocked"
    elif "warning" in severities:
        status = "review"
    else:
        status = "ready"
    return ResearchQualityGate(
        status=status,
        findings=findings,
        policy_version=policy.policy_id,
        policy_snapshot=policy.snapshot(),
    )


def extract_run_and_dependencies(
    job: JobRun,
    result: dict[str, object],
) -> tuple[PythonBacktestRunRead | None, list[dict[str, Any]]]:
    if job.job_type == JobType.PYTHON_BACKTEST.value:
        run = PythonBacktestRunRead.model_validate(result)
        return run, [dependency.model_dump(mode="json") for dependency in run.data_dependencies]
    if job.job_type == JobType.PYTHON_PARAMETER_SCAN.value:
        scan = PythonBacktestParameterScanRead.model_validate(result)
        dependencies = [
            dependency.model_dump(mode="json")
            for candidate in scan.results
            for dependency in candidate.run.data_dependencies
        ]
        return (
            scan.results[0].run if scan.results else None,
            dependencies,
        )
    raise ValueError(f"不支持的研究任务类型：{job.job_type}")


def evaluate_data_dependencies(
    dependencies: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    findings_by_code: dict[str, dict[str, Any]] = {}
    for dependency in dependencies:
        code = str(dependency["data_item_code"])
        current = findings_by_code.get(code)
        if current is None or (current["status"] == "ready" and dependency["status"] != "ready"):
            status = str(dependency["status"])
            findings_by_code[code] = {
                "rule_code": f"data_dependency:{code}",
                "category": "data_quality",
                "severity": "info" if status == "ready" else "blocking",
                "data_item_code": code,
                "status": status,
                "record_count": int(dependency["record_count"]),
                "latest_observed_at": dependency["latest_observed_at"],
                "message": str(dependency["message"]),
            }
    return [findings_by_code[code] for code in sorted(findings_by_code)]


def evaluate_run_statistics(
    run: PythonBacktestRunRead | None,
    policy: ResearchAcceptancePolicy,
) -> list[dict[str, Any]]:
    if run is None:
        return [
            {
                "rule_code": "parameter_scan_has_candidate",
                "category": "statistical_reliability",
                "severity": "blocking",
                "status": "blocked",
                "actual": 0,
                "threshold": 1,
                "message": "参数扫描没有可验收候选结果。",
            }
        ]

    observation_count = len(run.equity)
    trade_count = integer_metric(run.metrics, "trade_count", len(run.trades))
    max_drawdown = abs(decimal_metric(run.metrics, "max_drawdown"))
    average_turnover = decimal_metric(
        run.metrics,
        "average_daily_turnover",
    )
    return [
        threshold_finding(
            rule_code="minimum_observations",
            label="有效观测数",
            actual=observation_count,
            threshold=policy.minimum_observations,
            passed=observation_count >= policy.minimum_observations,
            severity="warning",
            message=(
                f"有效观测 {observation_count} 个，少于建议的 "
                f"{policy.minimum_observations} 个交易日；批准前应补充更长样本。"
            ),
        ),
        threshold_finding(
            rule_code="minimum_trades",
            label="交易次数",
            actual=trade_count,
            threshold=policy.minimum_trades,
            passed=trade_count >= policy.minimum_trades,
            severity="blocking",
            message="回测没有产生交易，无法验证策略执行与成本假设。",
        ),
        threshold_finding(
            rule_code="maximum_drawdown",
            label="最大回撤",
            actual=str(max_drawdown),
            threshold=str(policy.maximum_drawdown),
            passed=max_drawdown <= policy.maximum_drawdown,
            severity="warning",
            message=(
                f"最大回撤 {max_drawdown:.2%} 超过个人中低频策略默认关注线 "
                f"{policy.maximum_drawdown:.0%}。"
            ),
        ),
        threshold_finding(
            rule_code="maximum_average_daily_turnover",
            label="日均换手",
            actual=str(average_turnover),
            threshold=str(policy.maximum_average_daily_turnover),
            passed=average_turnover <= policy.maximum_average_daily_turnover,
            severity="warning",
            message=(
                f"日均换手 {average_turnover:.2%} 超过中低频策略默认关注线 "
                f"{policy.maximum_average_daily_turnover:.0%}。"
            ),
        ),
    ]


def threshold_finding(
    *,
    rule_code: str,
    label: str,
    actual: object,
    threshold: object,
    passed: bool,
    severity: str,
    message: str,
) -> dict[str, Any]:
    return {
        "rule_code": rule_code,
        "category": "statistical_reliability",
        "severity": "info" if passed else severity,
        "status": "passed" if passed else ("blocked" if severity == "blocking" else "warning"),
        "actual": actual,
        "threshold": threshold,
        "message": (f"{label}符合策略要求。" if passed else message),
    }


def decimal_metric(metrics: dict[str, Any], key: str) -> Decimal:
    value = metrics.get(key, 0)
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return Decimal("Infinity")
    return parsed if parsed.is_finite() else Decimal("Infinity")


def integer_metric(
    metrics: dict[str, Any],
    key: str,
    fallback: int,
) -> int:
    value = metrics.get(key, fallback)
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
