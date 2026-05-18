import type { PerformanceDailyRead } from "@/types/review";

export function formatLocalDate(value: Date) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function monthStart(value: Date) {
  return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, "0")}-01`;
}

export function monthEnd(value: Date) {
  return formatLocalDate(new Date(value.getFullYear(), value.getMonth() + 1, 0));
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
