import type { OpenApiSchemas } from "@/types/openapi.generated";

type Market = OpenApiSchemas["MarketEnvironmentStateRead"]["market"];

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
