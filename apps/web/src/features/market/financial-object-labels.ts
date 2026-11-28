import type { OpenApiSchemas } from "@/types/openapi.generated";

type FinancialObject = OpenApiSchemas["FinancialObjectRead"];

export const capabilityLabels: Record<FinancialObject["capabilities"][number], string> = {
  tradable: "可作为交易标的",
  market_series: "行情序列",
  constituents: "成分或成员",
  classifiable: "可分类",
  fundamentals: "基本面",
  exposure: "风险暴露",
};

export const tradingAccessLabels: Record<FinancialObject["trading_access"], string> = {
  direct: "可作为交易标的",
  through_constituents: "通过组成证券交易",
  none: "不可直接交易",
  unverified: "交易属性待核实",
};
