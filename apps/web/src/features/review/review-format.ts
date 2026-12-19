import type { StockLabel } from "@/features/market/stock-label";
import { currentChinaMonthRange, todayChinaIsoDate } from "@/lib/time";
import type { StatusTone } from "@/components/ui/status-pill";
import type { TradeRead } from "@/types/order";
import type { PerformanceDailyRead } from "@/types/review";

export function formatLocalDate(value: Date) {
  return todayChinaIsoDate(value);
}

export function monthStart(value: Date) {
  return currentChinaMonthRange(value).start;
}

export function monthEnd(value: Date) {
  return currentChinaMonthRange(value).end;
}

export function formatPercent(value: string | number | null | undefined) {
  return `${(Number(value ?? 0) * 100).toFixed(2)}%`;
}

export function formatMoney(value: string | number | null | undefined) {
  const parsed = Number(value ?? 0);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return parsed.toLocaleString("zh-CN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export function formatQuantity(value: string | number | null | undefined) {
  const parsed = Number(value ?? 0);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return parsed.toLocaleString("zh-CN", {
    maximumFractionDigits: 4,
  });
}

export function splitLines(value: string) {
  return value
    .split(/\n|,/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function totalRealizedPnl(items: PerformanceDailyRead[]) {
  return items.reduce((total, item) => total + Number(item.realized_pnl), 0);
}

export function outcomeText(value: string) {
  const labels: Record<string, string> = {
    flat: "持平",
    loss: "亏损",
    process_error: "流程错误",
    win: "盈利",
  };
  return labels[value] ?? value;
}

export function tradeSideText(side: string) {
  if (side === "buy") {
    return "买入";
  }

  if (side === "sell") {
    return "卖出";
  }

  return side;
}

export function brokerTypeText(brokerType: string) {
  const labels: Record<string, string> = {
    paper: "模拟券商",
    simulated: "本地模拟",
  };

  return labels[brokerType] ?? brokerType;
}

export function mistakeTypeText(mistakeType: string) {
  const labels: Record<string, string> = {
    data_quality: "数据质量",
    discipline: "纪律偏差",
    execution_delay: "执行延迟",
    risk_control: "风控遗漏",
  };

  return labels[mistakeType] ?? mistakeType;
}

export function mistakeSeverityText(severity: string) {
  const labels: Record<string, string> = {
    high: "高",
    low: "低",
    medium: "中",
  };

  return labels[severity] ?? severity;
}

export function mistakeSeverityTone(severity: string): StatusTone {
  if (severity === "high") {
    return "failed";
  }

  if (severity === "medium") {
    return "degraded";
  }

  return "neutral";
}

export function mistakeSummaryText(summary: Record<string, unknown>) {
  const items = Object.entries(summary)
    .map(([type, value]) => {
      const count = typeof value === "number" ? value : Number(value || 0);
      return { count, type };
    })
    .filter((item) => Number.isFinite(item.count) && item.count > 0);

  if (items.length === 0) {
    return "暂无错误分布";
  }

  return items
    .map((item) => `${mistakeTypeText(item.type)} ${item.count} 项`)
    .join("、");
}

export function tradeSummaryText(
  trade: Pick<TradeRead, "market" | "price" | "quantity" | "side" | "symbol">,
  label: StockLabel = (symbol) => symbol,
) {
  return `${trade.market} ${label(trade.symbol, undefined, trade.market)} / ${tradeSideText(trade.side)} / ${formatQuantity(trade.quantity)} @ ${formatMoney(trade.price)}`;
}
