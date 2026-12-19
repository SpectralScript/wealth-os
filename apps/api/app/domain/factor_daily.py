"""从公共研究报告提取目录摘要，不在宿主重算因子指标。"""

from datetime import date
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.core.time import now_china

CATALOG_HORIZON = 20


class FactorDailySummary(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    state: Literal[
        "available", "sampled", "insufficient", "no_data", "unsupported", "pending", "failed"
    ]
    checked_at: AwareDatetime
    evaluated_at: AwareDatetime | None = None
    closed_through: date | None = None
    sample_start: date | None = None
    sample_end: date | None = None
    first_ic_date: date | None = None
    latest_pair_date: date | None = None
    market_wide: bool | None = None
    pool_count: int | None = None
    pool_preview: list[str] = Field(default_factory=list, max_length=6)
    covered_entity_count: int | None = None
    expansion: Literal["running", "limited", "retry"] | None = None
    rank_dates: list[date] = Field(default_factory=list, max_length=24)
    rank_counts: list[int] = Field(default_factory=list, max_length=24)
    object_type: str | None = None
    mode: str | None = None
    horizon: int = CATALOG_HORIZON
    evaluation_id: str | None = None
    paired_count: int | None = None
    ic: float | None = None
    rank_ic: float | None = None
    pearson_icir: float | None = None
    ic_positive_ratio: float | None = None
    ic_section_count: int | None = None
    monotonicity: float | None = None
    top_bucket_target_turnover: float | None = None
    rank_ic_p_value: float | None = None
    rank_ic_q_value: float | None = None
    rank_ic_interval: list[float] | None = Field(default=None, min_length=2, max_length=2)
    missing_metrics: list[str] | None = None
    rank_icir: float | None = None
    rank_ic_positive_ratio: float | None = None
    coverage_rate: float | None = None
    long_short_return: float | None = None
    ic_values: list[float | None] = Field(default_factory=list, max_length=24)
    spread_values: list[float | None] = Field(default_factory=list, max_length=24)
    rank_series: list[float] = Field(default_factory=list, max_length=24)


def summarize_factor(report: dict[str, Any]) -> FactorDailySummary:
    state = report["state"]
    evaluation = report.get("evaluation") or {}
    if evaluation.get("horizon") != CATALOG_HORIZON or state != "available":
        evaluation = {}
    if state == "available" and (
        not evaluation.get("paired_count") or evaluation.get("rank_ic") is None
    ):
        state = "insufficient"
    if state == "available" and report.get("sample_profile") == "sampled":
        state = "sampled"
    scope = report.get("scope") or {}
    pool = list(dict.fromkeys(scope.get("group_codes") or scope.get("symbols") or []))
    sample_start = (
        evaluation.get("sample_start") or scope.get("holdout_start") or scope.get("start")
    )
    sample_end = evaluation.get("sample_end") or scope.get("end")
    if not evaluation.get("paired_count"):
        evaluation = {"paired_count": evaluation.get("paired_count")}
    series = evaluation.get("ic_series") or []
    recent = series[-24:]
    # 分组报告可能缺少部分截面，必须按因子日与 Rank IC 对齐。
    spreads = {
        str(group["sample_date"]): group.get("long_short_return")
        for group in evaluation.get("group_returns") or [] if group.get("sample_date")
    }
    cross = evaluation.get("mode") == "cross_section"
    # 只使用本周期本样本的检验。跨周期共同样本可能与当前摘要不同。
    significance = evaluation
    if evaluation.get("comparison_sample") == "per_horizon":
        comparison = next((item for item in evaluation.get("horizon_comparison") or []
                           if item.get("horizon") == CATALOG_HORIZON), {})
        significance = {**comparison, **evaluation}
    summary = FactorDailySummary(
        state=state, checked_at=now_china(),
        evaluated_at=report.get("evaluated_at"), closed_through=report.get("closed_through"),
        object_type=scope.get("object_type"),
        market_wide=scope.get("market_wide"),
        pool_count=len(pool) or None, pool_preview=pool[:6],
        covered_entity_count=(evaluation.get("coverage") or {}).get("covered_entity_count"),
        first_ic_date=series[0].get("cross_section") if series else None,
        latest_pair_date=(evaluation.get("charts") or {}).get("latest_pair_date"),
        rank_dates=[row["cross_section"] for row in recent]
        if all(row.get("cross_section") for row in recent) else [],
        rank_counts=[row["observation_count"] for row in recent]
        if all(row.get("observation_count") is not None for row in recent) else [],
        coverage_rate=(evaluation.get("coverage") or {}).get("coverage_rate"),
        ic_values=[row.get("ic") for row in recent],
        spread_values=[spreads.get(str(row.get("cross_section"))) for row in recent],
        rank_series=[row["rank_ic"] for row in recent],
        evaluation_id=evaluation.get("evaluation_id"),
        sample_start=sample_start, sample_end=sample_end,
        mode=evaluation.get("mode"),
        paired_count=evaluation.get("paired_count"),
        ic=evaluation.get("ic"),
        rank_ic=evaluation.get("rank_ic"),
        ic_section_count=(evaluation.get("ic_section_count") or len(series)) if cross else None,
        pearson_icir=evaluation.get("pearson_icir") if cross else None,
        ic_positive_ratio=evaluation.get("ic_positive_ratio") if cross else None,
        monotonicity=evaluation.get("monotonicity") if cross else None,
        top_bucket_target_turnover=(
            (evaluation.get("economics") or {}).get("top_bucket_target_turnover")
            if cross and scope.get("object_type") in {"stock", "etf"} else None
        ),
        rank_ic_interval=evaluation.get("rank_ic_interval") if cross else None,
        rank_ic_p_value=significance.get("rank_ic_p_value") if cross else None,
        rank_ic_q_value=significance.get("rank_ic_q_value") if cross else None,
        rank_icir=evaluation.get("rank_icir") if cross else None,
        rank_ic_positive_ratio=evaluation.get("rank_ic_positive_ratio") if cross else None,
        long_short_return=evaluation.get("long_short_return") if cross else None,
    )

    if state in {"available", "sampled"} and summary.mode in {"cross_section", "time_series"}:
        required = ["ic", "rank_ic", "coverage_rate", "paired_count"]
        if cross:
            required.extend((
                "pearson_icir", "rank_icir", "ic_positive_ratio", "rank_ic_positive_ratio",
                "long_short_return", "monotonicity",
            ))
            if summary.object_type in {"stock", "etf"}:
                required.append("top_bucket_target_turnover")
        summary.missing_metrics = [key for key in required if getattr(summary, key) is None]
        if cross and not summary.ic_section_count:
            summary.missing_metrics.append("ic_section_count")
    return summary
