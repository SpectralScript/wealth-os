import { currentChinaMonthRange, todayChinaIsoDate } from "@/lib/time";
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
  return Number(value ?? 0).toFixed(4);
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
