function formatRuleScalar(value: unknown): string {
  if (value === null || value === undefined) {
    return "暂无";
  }

  if (Array.isArray(value)) {
    return value.length > 0 ? value.map(formatRuleScalar).join("、") : "无";
  }

  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>).sort(([left], [right]) =>
      left.localeCompare(right),
    );
    return entries.length > 0
      ? entries.map(([key, item]) => `${key}: ${formatRuleScalar(item)}`).join("；")
      : "无";
  }

  return String(value);
}

const marketRuleLabels: Record<string, string> = {
  lot_size: "每手股数",
};

export function formatMarketMoney(value: string | number | null | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return parsed.toLocaleString("zh-CN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export function formatMarketPercent(value: string | number | null | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return `${(parsed * 100).toFixed(2)}%`;
}

export function formatMarketPrice(value: string | number | null | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return parsed.toLocaleString("zh-CN", {
    maximumFractionDigits: 4,
    minimumFractionDigits: 2,
  });
}

export function formatMarketVolume(value: string | number | null | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return parsed.toLocaleString("zh-CN", {
    maximumFractionDigits: 0,
  });
}

export const formatMarketTurnover = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 }).format;

export function formatMarketRuleName(ruleCode: string) {
  return marketRuleLabels[ruleCode] ?? ruleCode;
}

export function formatMarketRuleValue(value: Record<string, unknown>) {
  return Object.entries(value)
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([key, item]) => `${formatMarketRuleName(key)}: ${formatRuleScalar(item)}`)
    .join(" · ");
}

export function formatTradingSession(session: {
  name: string;
  start_time: string;
  end_time: string;
}) {
  return `${session.name} ${session.start_time.slice(0, 5)}-${session.end_time.slice(0, 5)}`;
}

export function newsEventTypeText(eventType: string) {
  const labels: Record<string, string> = {
    announcement: "公告事件",
    earnings: "业绩公告",
    macro: "宏观事件",
    news: "新闻",
  };
  return labels[eventType] ?? labels[eventType.toLowerCase()] ?? eventType;
}
