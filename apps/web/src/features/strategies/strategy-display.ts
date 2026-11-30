import { businessNumber } from "@/lib/business-number";

function parseStrategyCode(code: string) {
  const match = /^S?([A-F])(?:-?0?([1-3]))?(?:(?:-GRP-)?([AB]))?(?:-(V|EXP)(\d+))?$/.exec(code);
  if (!match) return undefined;
  const [, family, sequence, group, revision, revisionNumber] = match;
  if ((sequence === "3" && family !== "C") || (group && (family !== "F" || !sequence))) return undefined;
  return { family, sequence, group, revision, revisionNumber };
}

export function strategyDisplayCode(code: string) {
  const item = parseStrategyCode(code);
  if (!item) return code;
  const prefix = `S${item.family}`;
  const strategy = item.sequence ? businessNumber(prefix, item.sequence) : prefix;
  const group = item.group ? `-GRP-${item.group}` : "";
  const revision = item.revision ? `-${item.revision}${item.revisionNumber.padStart(2, "0")}` : "";
  return `${strategy}${group}${revision}`;
}

export function strategyIdentity(code: string) {
  const item = parseStrategyCode(code);
  if (!item || item.group || item.revision) return code;
  return `${item.family}${item.sequence ?? ""}`;
}
