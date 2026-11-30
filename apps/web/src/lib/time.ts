export const CHINA_TIME_ZONE = "Asia/Shanghai";

function partsForChinaDate(value: Date) {
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: CHINA_TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).formatToParts(value);

  return Object.fromEntries(parts.map((part) => [part.type, part.value]));
}

export function formatChinaDateTime(value: string | Date | null | undefined) {
  if (!value) {
    return "尚无记录";
  }
  const date = typeof value === "string" ? new Date(value) : value;
  const parts = partsForChinaDate(date);
  return `${Number(parts.year)}/${Number(parts.month)}/${Number(parts.day)} ${parts.hour}:${parts.minute}:${parts.second}`;
}

export function todayChinaIsoDate(value: Date = new Date()) {
  const parts = partsForChinaDate(value);
  return `${parts.year}-${parts.month}-${parts.day}`;
}

export function currentChinaIsoMonth(value: Date = new Date()) {
  const parts = partsForChinaDate(value);
  return `${parts.year}-${parts.month}`;
}

export function currentChinaMonthRange(value: Date = new Date()) {
  const month = currentChinaIsoMonth(value);
  const [yearValue, monthValue] = month.split("-").map((part) => Number(part));
  const lastDay = new Date(Date.UTC(yearValue, monthValue, 0)).getUTCDate();
  return {
    start: `${month}-01`,
    end: `${month}-${String(lastDay).padStart(2, "0")}`,
  };
}

export function nowChinaIsoString(value: Date = new Date()) {
  const parts = partsForChinaDate(value);
  return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}:${parts.second}+08:00`;
}

export function shiftIsoDateMonths(date: string, months: number): string {
  const [year, month, day] = date.split("-").map(Number);
  const lastDay = new Date(Date.UTC(year, month + months, 0)).getUTCDate();
  return new Date(Date.UTC(year, month + months - 1, Math.min(day, lastDay))).toISOString().slice(0, 10);
}
