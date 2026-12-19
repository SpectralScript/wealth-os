// 仅按市场当地的自然日对照日 K，不推断首个可交易时点。
export function marketPublicationDate(timestamp: string, timezone: string) {
  if (!timezone || !/(Z|[+-]\d\d:\d\d)$/i.test(timestamp)) return null;
  const instant = new Date(timestamp);
  if (!Number.isFinite(instant.getTime())) return null;
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit",
    }).formatToParts(instant);
    const field = (name: string) => parts.find(part => part.type === name)?.value;
    return [field("year"), field("month"), field("day")].join("-");
  } catch {
    return null;
  }
}
