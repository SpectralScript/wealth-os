"""对既有因子生命周期记录提供差异计算。"""

def monitor_factor(
    baseline: dict[str, float | None],
    observed: dict[str, float | None],
) -> dict[str, float | None]:
    from wealth_quant.features import factor_monitoring_changes

    return factor_monitoring_changes(baseline, observed)
