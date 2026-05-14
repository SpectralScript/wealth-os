function formatRuleScalar(value: unknown): string {
  if (value === null) {
    return "null";
  }

  if (Array.isArray(value) || typeof value === "object") {
    return JSON.stringify(value);
  }

  return String(value);
}

export function formatMarketRuleValue(value: Record<string, unknown>) {
  return Object.entries(value)
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([key, item]) => `${key}: ${formatRuleScalar(item)}`)
    .join(" · ");
}

export function formatTradingSession(session: {
  name: string;
  start_time: string;
  end_time: string;
}) {
  return `${session.name} ${session.start_time.slice(0, 5)}-${session.end_time.slice(0, 5)}`;
}
