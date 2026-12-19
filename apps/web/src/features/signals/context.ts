import type { OpenApiSchemas } from "@/types/openapi.generated";

export const weeklyCode = "weekly_uptrend_pullback";
export const weeklyName = "周线稳涨回踩";
export type EventContext = {
  day: string;
  label: string;
  reason: string;
  batch?: string;
  code?: string;
  href?: string;
};

export function stockSymbol(symbol: string) {
  return symbol.trim().toUpperCase().replace(/\.SS$/, ".SH");
}

export function eventLink(symbol: string, day: string, code: string, batch?: string | null) {
  const params = new URLSearchParams({ signal: code === weeklyCode ? "weekly" : code, day, symbol });
  if (batch) params.set("batch", batch);
  return "/market/anomalies?" + params;
}

export function weeklyReason(item: OpenApiSchemas["MarketAnomalyRead"]) {
  const evidence = item.weekly_pullback;
  if (!evidence) return "历史阶段与支撑依据待核对";
  const stage = evidence.stage === "confirmed" ? "反弹确认" : "回踩观察";
  return [
    stage,
    item.weekly_touch_date && "触及 " + item.weekly_touch_date,
    "日线 MA" + evidence.support_period,
    "距支撑 " + (evidence.close_to_support * 100).toFixed(2) + "%",
  ]
    .filter(Boolean)
    .join(" · ");
}

export function eventHistory(page: OpenApiSchemas["MarketHistoryPageRead"], symbol: string, day: string) {
  if (
    page.kind !== "stock" ||
    page.symbol !== symbol ||
    (page.adjustment && page.adjustment !== "raw") ||
    !["ok", "empty"].includes(page.status)
  )
    throw new Error("历史价格口径或来源待核对");
  return page.rows.filter((row) => row.trade_date <= day).sort((a, b) => a.trade_date.localeCompare(b.trade_date));
}
