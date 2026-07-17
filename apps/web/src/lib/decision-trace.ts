export type DecisionSource = {
  href: string | null;
  label: string;
};

export function buildDecisionSource(
  sourceType: string | null | undefined,
  sourceId: string | null | undefined,
): DecisionSource {
  const normalizedType = sourceType?.trim().toLowerCase() ?? "";
  const normalizedId = sourceId?.trim() ?? "";

  if (["signal", "strategy_signal"].includes(normalizedType)) {
    return {
      href: normalizedId
        ? `/research/signal-desk?signal_id=${encodeURIComponent(normalizedId)}`
        : "/research/signal-desk",
      label: normalizedId ? "策略信号" : "策略信号（来源缺失）",
    };
  }

  if (normalizedType === "manual" || !normalizedType) {
    return { href: null, label: "手工交易意图" };
  }

  return {
    href: null,
    label: normalizedId ? `${sourceType} · ${normalizedId}` : sourceType ?? "未知来源",
  };
}
