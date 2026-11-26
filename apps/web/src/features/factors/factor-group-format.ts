const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumSignificantDigits: 6 });

export function formatGroupReturn(value: number | null | undefined) {
  if (value == null) return "—";
  return percent.format(value === 0 ? 0 : value);
}

export function groupLabel(group: string, last: string) {
  return `第 ${group} 组${group === "1" ? "（低分）" : group === last ? "（高分）" : ""}`;
}
