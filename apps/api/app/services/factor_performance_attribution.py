from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import PerformanceDaily

FACTOR_PERFORMANCE_ATTRIBUTION_MODEL_VERSION = "snapshot-factor-attribution-v3"
ZERO = Decimal("0")


def build_factor_performance_attribution(
    db: Session,
    *,
    user_id: str,
    portfolio_id: str,
    performance_items: list[PerformanceDaily],
) -> dict[str, object]:
    del db, user_id, portfolio_id
    if not performance_items:
        return _empty_result(
            status="empty",
            findings=["所选区间没有可用于因子归因的已对账日度绩效。"],
        )
    return _empty_result(
        status="not_configured",
        findings=[
            "目标数据平台尚未发布包含组合期初权重与因子收益的绩效归因资产；"
            "系统不会回退读取已删除的因子暴露热表。"
        ],
    )


def _empty_result(
    *,
    status: str,
    findings: list[str],
) -> dict[str, object]:
    return {
        "status": status,
        "findings": findings,
        "model_version": FACTOR_PERFORMANCE_ATTRIBUTION_MODEL_VERSION,
        "attribution_mode": "frozen_snapshot_release",
        "methodology": "只接受固定 Snapshot/Release 的期初权重和因子收益。",
        "observation_count": 0,
        "configured_observation_count": 0,
        "covered_observation_count": 0,
        "uncovered_observation_count": 0,
        "coverage_ratio": ZERO,
        "average_instrument_coverage_ratio": None,
        "model_releases": [],
        "factor_contributions": [],
        "industry_contributions": [],
        "categorical_control_contributions": [],
        "intercept_contribution": None,
        "residual_contribution": None,
        "total_linked_return": None,
        "reconciliation_difference": None,
        "daily_points": [],
    }
