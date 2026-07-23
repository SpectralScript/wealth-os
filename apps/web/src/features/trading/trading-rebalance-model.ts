import type { FactorModelReleaseRead } from "@/types/research";
import type {
  MarketShock,
  TransactionCostProfile,
} from "@/types/rebalance";

import { formatPercent } from "./trading-format";

export type AllocationDraft = {
  id: string;
  market: string;
  symbol: string;
  weightPercent: string;
};

export type StrategySleeveDraft = {
  id: string;
  strategyVersionId: string;
  allocationWeightPercent: string;
  positions: AllocationDraft[];
};

export type FactorLimitDraft = {
  id: string;
  factorCode: string;
  minimumValue: string;
  maximumValue: string;
};
export const DEFAULT_TRANSACTION_COSTS: TransactionCostProfile[] = [
  {
    market: "CN",
    model_version: "transaction-cost-v2",
    currency: "CNY",
    commission_bps: "2.5",
    min_commission: "5",
    commission_per_unit: "0",
    max_commission: "0",
    commission_rounding_increment: "0.01",
    buy_tax_bps: "0.1",
    sell_tax_bps: "5.1",
    slippage_bps: "5",
    effective_from: "2023-08-28",
    source_as_of: "2026-07-19",
    source_urls: [
      "https://one.sse.com.cn/onething/gptz/",
      "https://www.sse.com.cn/services/tradingservice/charge/ssecharge/",
    ],
    fee_components: [
      {
        code: "cn_transfer_fee",
        name: "证券过户费",
        category: "tax",
        sides: ["buy", "sell"],
        basis: "notional",
        rate: "0.1",
        minimum: "0",
        maximum: "0",
        rounding_increment: "0.01",
        rounding_mode: "half_up",
      },
      {
        code: "cn_stamp_duty",
        name: "证券交易印花税",
        category: "tax",
        sides: ["sell"],
        basis: "notional",
        rate: "5",
        minimum: "0",
        maximum: "0",
        rounding_increment: "0.01",
        rounding_mode: "half_up",
      },
    ],
  },
  {
    market: "HK",
    model_version: "transaction-cost-v2",
    currency: "HKD",
    commission_bps: "3",
    min_commission: "0",
    commission_per_unit: "0",
    max_commission: "0",
    commission_rounding_increment: "0.01",
    buy_tax_bps: "11.27",
    sell_tax_bps: "11.27",
    slippage_bps: "8",
    effective_from: "2023-11-17",
    source_as_of: "2026-07-19",
    source_urls: [
      "https://www.hkex.com.hk/Services/Rules-and-Forms-and-Fees/Fees/Securities-%28Hong-Kong%29/Trading/Transaction?sc_lang=en",
      "https://www.hkex.com.hk/Services/Rules-and-Forms-and-Fees/Fees/Securities-%28Hong-Kong%29/Clearing-and-Settlement/Operational?sc_lang=en",
    ],
    fee_components: [
      {
        code: "hk_stamp_duty",
        name: "股票印花税",
        category: "tax",
        sides: ["buy", "sell"],
        basis: "notional",
        rate: "10",
        minimum: "0",
        maximum: "0",
        rounding_increment: "1",
        rounding_mode: "ceiling",
      },
      {
        code: "hk_sfc_levy",
        name: "证监会交易征费",
        category: "tax",
        sides: ["buy", "sell"],
        basis: "notional",
        rate: "0.27",
        minimum: "0",
        maximum: "0",
        rounding_increment: "0.01",
        rounding_mode: "half_up",
      },
      {
        code: "hk_afrc_levy",
        name: "财汇局交易征费",
        category: "tax",
        sides: ["buy", "sell"],
        basis: "notional",
        rate: "0.015",
        minimum: "0",
        maximum: "0",
        rounding_increment: "0.01",
        rounding_mode: "half_up",
      },
      {
        code: "hk_trading_fee",
        name: "交易费",
        category: "tax",
        sides: ["buy", "sell"],
        basis: "notional",
        rate: "0.565",
        minimum: "0",
        maximum: "0",
        rounding_increment: "0.01",
        rounding_mode: "half_up",
      },
      {
        code: "hk_settlement_fee",
        name: "股份交收费",
        category: "tax",
        sides: ["buy", "sell"],
        basis: "notional",
        rate: "0.42",
        minimum: "0",
        maximum: "0",
        rounding_increment: "0.01",
        rounding_mode: "half_up",
      },
    ],
  },
  {
    market: "US",
    model_version: "transaction-cost-v2",
    currency: "USD",
    commission_bps: "0",
    min_commission: "0",
    commission_per_unit: "0",
    max_commission: "0",
    commission_rounding_increment: "0.01",
    buy_tax_bps: "0",
    sell_tax_bps: "0.206",
    slippage_bps: "5",
    effective_from: "2026-04-04",
    source_as_of: "2026-07-19",
    source_urls: [
      "https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2",
      "https://www.finra.org/rules-guidance/rule-filings/sr-finra-2024-019/fee-adjustment-schedule",
    ],
    fee_components: [
      {
        code: "us_sec_section_31",
        name: "SEC Section 31 规费",
        category: "tax",
        sides: ["sell"],
        basis: "notional",
        rate: "0.206",
        minimum: "0",
        maximum: "0",
        rounding_increment: "0.01",
        rounding_mode: "half_up",
      },
      {
        code: "us_finra_taf",
        name: "FINRA 交易活动费",
        category: "tax",
        sides: ["sell"],
        basis: "quantity",
        rate: "0.000195",
        minimum: "0",
        maximum: "9.79",
        rounding_increment: "0.01",
        rounding_mode: "half_up",
      },
    ],
  },
];
export const DEFAULT_MARKET_SHOCKS: MarketShock[] = [
  { market: "CN", shock: "-0.20" },
  { market: "HK", shock: "-0.25" },
  { market: "US", shock: "-0.25" },
];
export type FactorCatalogDefinition = {
  code: string;
  label: string;
  scale: number;
  unitLabel: string;
  defaultMinimumValue: string;
  defaultMaximumValue: string;
};

export const FACTOR_CATALOG: FactorCatalogDefinition[] = [
  {
    code: "realized_volatility_60d",
    label: "60 日波动率",
    scale: 100,
    unitLabel: "%",
    defaultMinimumValue: "",
    defaultMaximumValue: "50",
  },
  {
    code: "momentum_12_1",
    label: "12-1 动量",
    scale: 100,
    unitLabel: "%",
    defaultMinimumValue: "-20",
    defaultMaximumValue: "",
  },
  {
    code: "market_beta_252d",
    label: "252 日市场 Beta",
    scale: 1,
    unitLabel: "倍",
    defaultMinimumValue: "",
    defaultMaximumValue: "1.30",
  },
];

export function factorCatalogForModel(
  modelCode: string,
  releases: FactorModelReleaseRead[],
): FactorCatalogDefinition[] {
  if (modelCode === "WEALTHQUANT_PRICE_STYLE_V1") {
    return FACTOR_CATALOG.filter((item) => item.code !== "market_beta_252d");
  }
  if (modelCode === "WEALTHQUANT_STYLE_RISK_V2") {
    return FACTOR_CATALOG;
  }
  const release = releases.find((item) => item.model_code === modelCode);
  return (
    release?.factor_definitions.map((item) => ({
      code: item.code,
      label: item.name,
      scale: 1,
      unitLabel: "σ",
      defaultMinimumValue: "-1",
      defaultMaximumValue: "1",
    })) ?? []
  );
}

export function factorLimitDraft(
  factorCode: string = FACTOR_CATALOG[0].code,
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
): FactorLimitDraft {
  const definition =
    catalog.find((item) => item.code === factorCode) ??
    catalog[0] ??
    FACTOR_CATALOG[0];
  return {
    id:
      globalThis.crypto?.randomUUID?.() ??
      `factor-limit-${Date.now()}-${Math.random()}`,
    factorCode: definition.code,
    minimumValue: definition.defaultMinimumValue,
    maximumValue: definition.defaultMaximumValue,
  };
}

export function defaultFactorLimitDrafts(
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
): FactorLimitDraft[] {
  return catalog.map((item) => factorLimitDraft(item.code, catalog));
}

export function factorLabel(
  factorCode: string,
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
): string {
  return catalog.find((item) => item.code === factorCode)?.label ?? factorCode;
}

export function factorDefinition(
  factorCode: string,
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
) {
  return catalog.find((item) => item.code === factorCode);
}

export function formatFactorBound(
  factorCode: string,
  value: string,
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
): string {
  const definition = factorDefinition(factorCode, catalog);
  return definition?.scale === 1
    ? `${Number(value).toFixed(2)}${definition.unitLabel}`
    : formatPercent(value);
}

export function emptyAllocation(): AllocationDraft {
  return {
    id: globalThis.crypto?.randomUUID?.() ?? `allocation-${Date.now()}-${Math.random()}`,
    market: "CN",
    symbol: "",
    weightPercent: "",
  };
}

export function emptyStrategySleeve(): StrategySleeveDraft {
  return {
    id: globalThis.crypto?.randomUUID?.() ?? `sleeve-${Date.now()}-${Math.random()}`,
    strategyVersionId: "",
    allocationWeightPercent: "",
    positions: [emptyAllocation()],
  };
}
