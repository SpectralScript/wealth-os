import { businessNumber, businessNumberLabel } from "@/lib/business-number";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Market = OpenApiSchemas["MarketEnvironmentStateRead"]["market"];

export const marketRegimeDetailHref = "/market/overview#v5-market-regime";
export function securityRegimeHref(symbol: string, kind: "stock" | "fund") {
  return `/market/overview?${new URLSearchParams({ security: symbol, securityKind: kind })}#market-security-regime`;
}

export const marketV5Names = {
  M0: "待分类", M1: "普涨趋势", M2: "结构性牛市", M3: "快速震荡轮动",
  M4: "下跌后修复", M5: "持续下跌", M6: "系统性风险",
} satisfies Record<Market | "M6", string>;

export function marketV5Label(code: string | null | undefined) {
  if (!code) return "状态待确认";
  const names: Readonly<Record<string, string>> = marketV5Names;
  return Object.hasOwn(names, code)
    ? businessNumberLabel("MKT", code.slice(1), names[code])
    : `${code} · 市场状态名称待核对`;
}

type RangeState = NonNullable<OpenApiSchemas["MarketEnvironmentStateRead"]["range_state"]>;
const rangeStates = { M3a: ["A", "活跃震荡"], M3b: ["B", "缩量震荡"], M3c: ["C", "高波动震荡"] } as const satisfies Record<RangeState, readonly [string, string]>;

export function marketRangeLabel(code: RangeState) {
  const [variant, name] = rangeStates[code];
  return `${businessNumber("MKT", 3)}-${variant} · ${name}`;
}

export const coreFactorPriorityLabels: Record<string, string> = {
  P0: businessNumberLabel("MKT-PRI", 0, "必需因子"),
  P1: businessNumberLabel("MKT-PRI", 1, "重点因子"),
};

const scopedRegimeStates: Readonly<Record<string, readonly [number, string]>> = {
  M0: [0, "待分类"], M2: [1, "上行"], M4: [2, "修复"], M5: [3, "下行"],
};

const scopedRegimeNames = {
  industry: ["IND", "行业"],
  theme: ["THM", "题材"],
  stock: ["STK", "个股"],
  fund: ["FND", "场内基金"],
} as const;

export function scopedRegimeLabel(code: string, scope: keyof typeof scopedRegimeNames) {
  if (!Object.hasOwn(scopedRegimeStates, code)) return "状态名称待核对";
  const [number, name] = scopedRegimeStates[code];
  const [prefix, subject] = scopedRegimeNames[scope];
  return businessNumberLabel(prefix, number, `${subject}${name}`);
}

export const mechanismNames = {
  trend: "趋势延续",
  reversion: "均值回归",
  structural: "结构性行情",
  risk: "风险释放",
} as const;

export type MarketMechanism = keyof typeof mechanismNames;

// 既有分类对应的研究视角，仅供解读。
export const mechanismByMarket: Record<Exclude<Market, "M0">, MarketMechanism> = {
  M1: "trend",
  M2: "structural",
  M3: "reversion",
  M4: "reversion",
  M5: "risk",
};
