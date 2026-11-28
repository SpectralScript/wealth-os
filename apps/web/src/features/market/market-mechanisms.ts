import type { OpenApiSchemas } from "@/types/openapi.generated";

type Market = OpenApiSchemas["MarketEnvironmentStateRead"]["market"];

export const marketRegimeNames: Record<Market, string> = {
  M0: "未知或混合", M1: "普涨牛市", M2: "结构性牛市", M3: "震荡市场",
  M4: "下跌后的反弹", M5: "持续下跌市场",
};

export const marketV5Names = {
  M0: "待分类", M1: "普涨趋势", M2: "结构性牛市", M3: "快速震荡轮动",
  M4: "下跌后修复", M5: "持续下跌", M6: "系统性风险",
} satisfies Record<Market | "M6", string>;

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
