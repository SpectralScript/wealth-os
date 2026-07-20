"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { ArrowRightLeft, Plus, Trash2 } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import {
  adjustRebalanceProposal,
  approveRebalanceProposal,
  batchApproveRebalanceProposals,
  calculateRebalanceProposal,
  convertRebalanceProposal,
  createInvestmentPolicy,
  createMultiStrategyTarget,
  createRiskBudget,
  createTargetPortfolio,
  fetchInvestmentPolicies,
  fetchRebalanceProposals,
  fetchRiskBudgets,
  fetchTargetPortfolios,
  rejectRebalanceProposal,
} from "@/lib/api/rebalance";
import {
  approveFxConversionPlan,
  confirmBrokerFxConversionSubmission,
  createRebalanceFxConversionPlan,
  executeFxConversionPlan,
  fetchFxConversionPlans,
  submitBrokerFxConversionPlan,
} from "@/lib/api/fx-conversion";
import { fetchFactorModelReleases, fetchStrategies } from "@/lib/api/research";
import { createRiskSnapshot } from "@/lib/api/risk";
import type { FxConversionPlanRead } from "@/types/fx-conversion";
import type { FactorModelReleaseRead } from "@/types/research";
import type { RiskSnapshotRead } from "@/types/risk";
import type {
  FactorLimit,
  InvestmentPolicyRead,
  MarketShock,
  RebalanceFxRequirementRead,
  RebalanceProposalRead,
  RiskBudgetRead,
  TargetPortfolioRead,
  TransactionCostProfile,
} from "@/types/rebalance";
import type { StrategyRead } from "@/types/strategy";
import type { TradingOverviewRead } from "@/types/trading";

import {
  formatDateTime,
  formatIndustryExposure,
  formatMoney,
  formatPercent,
  formatQuantity,
  sideText,
} from "./trading-format";
import { TradingOptimizationPanel } from "./trading-optimization-panel";
import { TradingSection } from "./trading-workspace-frame";

type AllocationDraft = {
  id: string;
  market: string;
  symbol: string;
  weightPercent: string;
};

type StrategySleeveDraft = {
  id: string;
  strategyVersionId: string;
  allocationWeightPercent: string;
  positions: AllocationDraft[];
};

type FactorLimitDraft = {
  id: string;
  factorCode: string;
  minimumValue: string;
  maximumValue: string;
};

type TradingRebalancePanelProps = {
  accessToken: string;
  onOverviewRefresh?: () => Promise<void>;
  overview: TradingOverviewRead;
};

const DEFAULT_TRANSACTION_COSTS: TransactionCostProfile[] = [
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
const DEFAULT_MARKET_SHOCKS: MarketShock[] = [
  { market: "CN", shock: "-0.20" },
  { market: "HK", shock: "-0.25" },
  { market: "US", shock: "-0.25" },
];
type FactorCatalogDefinition = {
  code: string;
  label: string;
  scale: number;
  unitLabel: string;
  defaultMinimumValue: string;
  defaultMaximumValue: string;
};

const FACTOR_CATALOG: FactorCatalogDefinition[] = [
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

function factorCatalogForModel(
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

function factorLimitDraft(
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

function defaultFactorLimitDrafts(
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
): FactorLimitDraft[] {
  return catalog.map((item) => factorLimitDraft(item.code, catalog));
}

function factorLabel(
  factorCode: string,
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
): string {
  return catalog.find((item) => item.code === factorCode)?.label ?? factorCode;
}

function factorDefinition(
  factorCode: string,
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
) {
  return catalog.find((item) => item.code === factorCode);
}

function formatFactorBound(
  factorCode: string,
  value: string,
  catalog: FactorCatalogDefinition[] = FACTOR_CATALOG,
): string {
  const definition = factorDefinition(factorCode, catalog);
  return definition?.scale === 1
    ? `${Number(value).toFixed(2)}${definition.unitLabel}`
    : formatPercent(value);
}

function emptyAllocation(): AllocationDraft {
  return {
    id: globalThis.crypto?.randomUUID?.() ?? `allocation-${Date.now()}-${Math.random()}`,
    market: "CN",
    symbol: "",
    weightPercent: "",
  };
}

function emptyStrategySleeve(): StrategySleeveDraft {
  return {
    id: globalThis.crypto?.randomUUID?.() ?? `sleeve-${Date.now()}-${Math.random()}`,
    strategyVersionId: "",
    allocationWeightPercent: "",
    positions: [emptyAllocation()],
  };
}

export function TradingRebalancePanel({
  accessToken,
  onOverviewRefresh,
  overview,
}: TradingRebalancePanelProps) {
  const { notify } = useNotifications();
  const portfolioId = overview.context.portfolio_id;
  const accountId = overview.context.account_id;
  const compatibleAccounts = useMemo(
    () =>
      overview.accounts.filter(
        (account) => account.portfolio_id === portfolioId,
      ),
    [overview.accounts, portfolioId],
  );
  const compatibleAccountKey = compatibleAccounts
    .map((account) => account.id)
    .sort()
    .join("|");
  const [targets, setTargets] = useState<TargetPortfolioRead[]>([]);
  const [proposals, setProposals] = useState<RebalanceProposalRead[]>([]);
  const [fxPlans, setFxPlans] = useState<FxConversionPlanRead[]>([]);
  const [policies, setPolicies] = useState<InvestmentPolicyRead[]>([]);
  const [riskBudgets, setRiskBudgets] = useState<RiskBudgetRead[]>([]);
  const [strategies, setStrategies] = useState<StrategyRead[]>([]);
  const [factorModelReleases, setFactorModelReleases] = useState<
    FactorModelReleaseRead[]
  >([]);
  const [selectedTargetId, setSelectedTargetId] = useState("");
  const [selectedProposalId, setSelectedProposalId] = useState("");
  const [targetRiskSnapshot, setTargetRiskSnapshot] =
    useState<RiskSnapshotRead | null>(null);
  const [selectedAccountIds, setSelectedAccountIds] = useState<string[]>(() =>
    compatibleAccounts.map((account) => account.id),
  );
  const [name, setName] = useState("核心目标组合");
  const [cashWeightPercent, setCashWeightPercent] = useState("10");
  const [rationale, setRationale] = useState("");
  const [allocations, setAllocations] = useState<AllocationDraft[]>([emptyAllocation()]);
  const [targetSourceMode, setTargetSourceMode] = useState<"manual" | "multi_strategy">(
    "manual",
  );
  const [strategySleeves, setStrategySleeves] = useState<StrategySleeveDraft[]>([
    emptyStrategySleeve(),
    emptyStrategySleeve(),
  ]);
  const [minTradeWeightPercent, setMinTradeWeightPercent] = useState("1");
  const [approvalNote, setApprovalNote] = useState("");
  const [adjustmentReason, setAdjustmentReason] = useState("");
  const [adjustmentQuantities, setAdjustmentQuantities] = useState<
    Record<string, string>
  >({});
  const [selectedBatchProposalIds, setSelectedBatchProposalIds] = useState<
    string[]
  >([]);
  const [batchApprovalNotes, setBatchApprovalNotes] = useState<
    Record<string, string>
  >({});
  const [policyName, setPolicyName] = useState("个人中低频投资政策");
  const [allowedMarkets, setAllowedMarkets] = useState("CN,HK,US");
  const [minCashPercent, setMinCashPercent] = useState("5");
  const [maxCashPercent, setMaxCashPercent] = useState("100");
  const [maxPositionPercent, setMaxPositionPercent] = useState("35");
  const [maxTurnoverPercent, setMaxTurnoverPercent] = useState("25");
  const [policyMinTradePercent, setPolicyMinTradePercent] = useState("1");
  const [benchmarkMarket, setBenchmarkMarket] = useState("");
  const [benchmarkSymbol, setBenchmarkSymbol] = useState("");
  const [transactionCosts, setTransactionCosts] = useState<TransactionCostProfile[]>(
    DEFAULT_TRANSACTION_COSTS,
  );
  const [riskBudgetName, setRiskBudgetName] = useState("个人中低频风险预算");
  const [maxStressLossPercent, setMaxStressLossPercent] = useState("25");
  const [maxPositionStressPercent, setMaxPositionStressPercent] = useState("10");
  const [enforceCovarianceRisk, setEnforceCovarianceRisk] = useState(true);
  const [maxAnnualizedVolatilityPercent, setMaxAnnualizedVolatilityPercent] =
    useState("30");
  const [maxDailyVarPercent, setMaxDailyVarPercent] = useState("3");
  const [maxConcentrationHhiPercent, setMaxConcentrationHhiPercent] =
    useState("30");
  const [enforceExposureLimits, setEnforceExposureLimits] = useState(false);
  const [industryClassificationScheme, setIndustryClassificationScheme] =
    useState("TUSHARE_INDUSTRY");
  const [maxIndustryWeightPercent, setMaxIndustryWeightPercent] = useState("40");
  const [maxCurrencyWeightPercent, setMaxCurrencyWeightPercent] = useState("100");
  const [enforceFactorLimits, setEnforceFactorLimits] = useState(false);
  const [factorModelCode, setFactorModelCode] = useState(
    "WEALTHQUANT_STYLE_RISK_V2",
  );
  const [factorLimitDrafts, setFactorLimitDrafts] = useState<FactorLimitDraft[]>(
    defaultFactorLimitDrafts,
  );
  const [factorExposureMaxAgeDays, setFactorExposureMaxAgeDays] = useState("7");
  const [enforceLiquidity, setEnforceLiquidity] = useState(true);
  const [liquidityLookbackDays, setLiquidityLookbackDays] = useState("20");
  const [maxDailyParticipationPercent, setMaxDailyParticipationPercent] =
    useState("10");
  const [maxPositionExitDays, setMaxPositionExitDays] = useState("5");
  const [marketShocks, setMarketShocks] = useState<MarketShock[]>(
    DEFAULT_MARKET_SHOCKS,
  );
  const [isLoading, setIsLoading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const selectedTarget = targets.find((target) => target.id === selectedTargetId) ?? null;
  const selectedProposal =
    proposals.find((proposal) => proposal.id === selectedProposalId) ??
    proposals.find((proposal) => proposal.target_portfolio_id === selectedTargetId) ??
    null;
  const activePolicy = policies.find((policy) => policy.status === "active") ?? null;
  const activeRiskBudget =
    riskBudgets.find((budget) => budget.status === "active") ?? null;
  const selectedTargetRiskBudget = selectedTarget
    ? riskBudgets.find(
        (budget) => budget.id === selectedTarget.risk_budget_id,
      ) ?? null
    : null;
  const factorCatalog = useMemo(
    () => factorCatalogForModel(factorModelCode, factorModelReleases),
    [factorModelCode, factorModelReleases],
  );
  const activeRiskFactorCatalog = useMemo(
    () =>
      activeRiskBudget
        ? factorCatalogForModel(
            activeRiskBudget.factor_model_code,
            factorModelReleases,
          )
        : FACTOR_CATALOG,
    [activeRiskBudget, factorModelReleases],
  );
  const selectedTargetFactorCatalog = useMemo(
    () =>
      factorCatalogForModel(
        selectedTargetRiskBudget?.factor_model_code ??
          "WEALTHQUANT_STYLE_RISK_V2",
        factorModelReleases,
      ),
    [factorModelReleases, selectedTargetRiskBudget?.factor_model_code],
  );
  const accountNames = useMemo(
    () => Object.fromEntries(overview.accounts.map((account) => [account.id, account.name])),
    [overview.accounts],
  );
  const editableMarkets = useMemo(
    () =>
      Array.from(
        new Set(
          allowedMarkets
            .split(",")
            .map((market) => market.trim().toUpperCase())
            .filter(Boolean),
        ),
      ),
    [allowedMarkets],
  );
  const totalWeightPercent = useMemo(
    () => {
      const investedWeight =
        targetSourceMode === "manual"
          ? allocations.reduce(
              (sum, allocation) => sum + Number(allocation.weightPercent || 0),
              0,
            )
          : strategySleeves.reduce(
              (sum, sleeve) => sum + Number(sleeve.allocationWeightPercent || 0),
              0,
            );
      return Number(cashWeightPercent || 0) + investedWeight;
    },
    [allocations, cashWeightPercent, strategySleeves, targetSourceMode],
  );

  useEffect(() => {
    setTargetRiskSnapshot(
      overview.risk_snapshots?.find(
        (snapshot) => snapshot.target_portfolio_id === selectedTargetId,
      ) ?? null,
    );
  }, [overview.risk_snapshots, selectedTargetId]);

  async function loadRebalanceData(preferredTargetId?: string, preferredProposalId?: string) {
    if (!portfolioId) {
      setTargets([]);
      setProposals([]);
      setRiskBudgets([]);
      setStrategies([]);
      setFxPlans([]);
      return;
    }
    setIsLoading(true);
    try {
      const [
        nextPolicies,
        nextRiskBudgets,
        nextTargets,
        nextProposals,
        nextStrategies,
        nextFactorModelReleases,
        nextFxPlans,
      ] =
        await Promise.all([
        fetchInvestmentPolicies(accessToken, portfolioId),
        fetchRiskBudgets(accessToken, portfolioId),
        fetchTargetPortfolios(accessToken, portfolioId),
        fetchRebalanceProposals(accessToken, portfolioId),
        fetchStrategies(accessToken),
        fetchFactorModelReleases(accessToken),
        fetchFxConversionPlans(accessToken, portfolioId),
      ]);
      setPolicies(nextPolicies);
      setRiskBudgets(nextRiskBudgets);
      setStrategies(nextStrategies);
      setFactorModelReleases(nextFactorModelReleases);
      setFxPlans(nextFxPlans);
      const nextActivePolicy = nextPolicies.find((policy) => policy.status === "active");
      if (nextActivePolicy) {
        setPolicyName(nextActivePolicy.name);
        setAllowedMarkets(nextActivePolicy.allowed_markets.join(","));
        setMinCashPercent(String(Number(nextActivePolicy.min_cash_weight) * 100));
        setMaxCashPercent(String(Number(nextActivePolicy.max_cash_weight) * 100));
        setMaxPositionPercent(String(Number(nextActivePolicy.max_position_weight) * 100));
        setMaxTurnoverPercent(String(Number(nextActivePolicy.max_turnover) * 100));
        setPolicyMinTradePercent(String(Number(nextActivePolicy.min_trade_weight) * 100));
        setBenchmarkMarket(nextActivePolicy.benchmark_market ?? "");
        setBenchmarkSymbol(nextActivePolicy.benchmark_symbol ?? "");
        setMinTradeWeightPercent(
          String(Number(nextActivePolicy.min_trade_weight) * 100),
        );
        setTransactionCosts(nextActivePolicy.transaction_costs);
      }
      const nextActiveRiskBudget = nextRiskBudgets.find(
        (budget) => budget.status === "active",
      );
      if (nextActiveRiskBudget) {
        setRiskBudgetName(nextActiveRiskBudget.name);
        setMaxStressLossPercent(
          String(Number(nextActiveRiskBudget.max_portfolio_stress_loss) * 100),
        );
        setMaxPositionStressPercent(
          String(
            Number(nextActiveRiskBudget.max_position_stress_contribution) * 100,
          ),
        );
        setMarketShocks(nextActiveRiskBudget.market_shocks);
        setEnforceCovarianceRisk(nextActiveRiskBudget.enforce_covariance_risk);
        setMaxAnnualizedVolatilityPercent(
          String(Number(nextActiveRiskBudget.max_annualized_volatility) * 100),
        );
        setMaxDailyVarPercent(
          String(Number(nextActiveRiskBudget.max_daily_var_ratio) * 100),
        );
        setMaxConcentrationHhiPercent(
          String(Number(nextActiveRiskBudget.max_concentration_hhi) * 100),
        );
        setEnforceExposureLimits(nextActiveRiskBudget.enforce_exposure_limits);
        setIndustryClassificationScheme(
          nextActiveRiskBudget.industry_classification_scheme,
        );
        setMaxIndustryWeightPercent(
          String(
            Number(
              (Number(nextActiveRiskBudget.max_industry_weight) * 100).toFixed(6),
            ),
          ),
        );
        setMaxCurrencyWeightPercent(
          String(
            Number(
              (Number(nextActiveRiskBudget.max_currency_weight) * 100).toFixed(6),
            ),
          ),
        );
        setEnforceFactorLimits(nextActiveRiskBudget.enforce_factor_limits);
        setFactorModelCode(nextActiveRiskBudget.factor_model_code);
        const activeFactorCatalog = factorCatalogForModel(
          nextActiveRiskBudget.factor_model_code,
          nextFactorModelReleases,
        );
        setFactorLimitDrafts(
          nextActiveRiskBudget.factor_limits.map((item) => {
            const scale =
              factorDefinition(item.factor_code, activeFactorCatalog)?.scale ??
              1;
            return {
              id:
                globalThis.crypto?.randomUUID?.() ??
                `factor-limit-${item.factor_code}-${Date.now()}-${Math.random()}`,
              factorCode: item.factor_code,
              minimumValue:
                item.minimum === null
                  ? ""
                  : String(Number(item.minimum) * scale),
              maximumValue:
                item.maximum === null
                  ? ""
                  : String(Number(item.maximum) * scale),
            };
          }),
        );
        setFactorExposureMaxAgeDays(
          String(nextActiveRiskBudget.factor_exposure_max_age_days),
        );
        setEnforceLiquidity(nextActiveRiskBudget.enforce_liquidity);
        setLiquidityLookbackDays(String(nextActiveRiskBudget.liquidity_lookback_days));
        setMaxDailyParticipationPercent(
          String(Number(nextActiveRiskBudget.max_daily_participation) * 100),
        );
        setMaxPositionExitDays(
          String(Number(nextActiveRiskBudget.max_position_exit_days)),
        );
      }
      setTargets(nextTargets);
      setProposals(nextProposals);
      const currentTarget = nextTargets.find(
        (target) => target.id === selectedTargetId,
      );
      const nextTargetId =
        preferredTargetId ??
        (currentTarget?.status === "active"
          ? selectedTargetId
          : nextTargets.find((target) => target.status === "active")?.id ??
            nextTargets[0]?.id ??
            "");
      setSelectedTargetId(nextTargetId);
      const nextProposalId =
        preferredProposalId ??
        nextProposals.find((proposal) => proposal.target_portfolio_id === nextTargetId)?.id ??
        "";
      setSelectedProposalId(nextProposalId);
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "再平衡数据加载失败。",
        variant: "error",
      });
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadRebalanceData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken, portfolioId]);

  useEffect(() => {
    const compatibleIds = compatibleAccountKey ? compatibleAccountKey.split("|") : [];
    setSelectedAccountIds((current) => {
      const valid = current.filter((id) => compatibleIds.includes(id));
      return valid.length > 0 ? valid : compatibleIds;
    });
  }, [compatibleAccountKey]);

  useEffect(() => {
    if (!selectedProposal) {
      setAdjustmentQuantities({});
      setAdjustmentReason("");
      return;
    }
    setAdjustmentQuantities(
      Object.fromEntries(
        selectedProposal.legs.map((leg) => [leg.id, leg.suggested_quantity]),
      ),
    );
    setAdjustmentReason("");
  }, [selectedProposal]);

  function importCurrentPositions() {
    const account = overview.accounts.find((item) => item.id === accountId);
    const cash = Number(account?.cash_balance ?? 0);
    const positionValues = overview.positions.map((position) => Number(position.market_value));
    const totalEquity = cash + positionValues.reduce((sum, value) => sum + value, 0);
    if (totalEquity <= 0 || overview.positions.length === 0) {
      notify({ message: "当前账户没有可载入的持仓权重。", variant: "error" });
      return;
    }

    const cashPercent = Number(((cash / totalEquity) * 100).toFixed(6));
    const nextAllocations: AllocationDraft[] = [];
    let assignedPercent = cashPercent;
    overview.positions.forEach((position, index) => {
      const isLast = index === overview.positions.length - 1;
      const weightPercent = isLast
        ? 100 - assignedPercent
        : Number(((Number(position.market_value) / totalEquity) * 100).toFixed(6));
      assignedPercent += weightPercent;
      nextAllocations.push({
        id: position.instrument_id ?? position.id,
        market: position.market,
        symbol: position.symbol,
        weightPercent: weightPercent.toFixed(6).replace(/\.?0+$/, ""),
      });
    });
    setCashWeightPercent(cashPercent.toFixed(6).replace(/\.?0+$/, ""));
    setAllocations(nextAllocations);
    notify({ message: "已按当前账户权益载入持仓与现金权重。", variant: "success" });
  }

  function updateAllocation(id: string, patch: Partial<AllocationDraft>) {
    setAllocations((current) =>
      current.map((allocation) =>
        allocation.id === id ? { ...allocation, ...patch } : allocation,
      ),
    );
  }

  function updateStrategySleeve(
    sleeveId: string,
    patch: Partial<Omit<StrategySleeveDraft, "id" | "positions">>,
  ) {
    setStrategySleeves((current) =>
      current.map((sleeve) =>
        sleeve.id === sleeveId ? { ...sleeve, ...patch } : sleeve,
      ),
    );
  }

  function updateSleevePosition(
    sleeveId: string,
    positionId: string,
    patch: Partial<AllocationDraft>,
  ) {
    setStrategySleeves((current) =>
      current.map((sleeve) =>
        sleeve.id === sleeveId
          ? {
              ...sleeve,
              positions: sleeve.positions.map((position) =>
                position.id === positionId
                  ? { ...position, ...patch }
                  : position,
              ),
            }
          : sleeve,
      ),
    );
  }

  function costProfileForMarket(market: string): TransactionCostProfile {
    return (
      transactionCosts.find((profile) => profile.market === market) ??
      DEFAULT_TRANSACTION_COSTS.find((profile) => profile.market === market) ?? {
        market,
        commission_bps: "0",
        min_commission: "0",
        buy_tax_bps: "0",
        sell_tax_bps: "0",
        slippage_bps: "0",
      }
    );
  }

  function updateTransactionCost(
    market: string,
    patch: Partial<TransactionCostProfile>,
  ) {
    setTransactionCosts((current) => {
      const existing =
        current.find((profile) => profile.market === market) ??
        DEFAULT_TRANSACTION_COSTS.find((profile) => profile.market === market) ?? {
          market,
          commission_bps: "0",
          min_commission: "0",
          buy_tax_bps: "0",
          sell_tax_bps: "0",
          slippage_bps: "0",
        };
      const next = { ...existing, ...patch, market };
      const remaining = current.filter((profile) => profile.market !== market);
      return [...remaining, next].sort((left, right) =>
        left.market.localeCompare(right.market),
      );
    });
  }

  function shockForMarket(market: string): MarketShock {
    return (
      marketShocks.find((shock) => shock.market === market) ??
      DEFAULT_MARKET_SHOCKS.find((shock) => shock.market === market) ?? {
        market,
        shock: "-0.20",
      }
    );
  }

  function updateMarketShock(market: string, shock: string) {
    setMarketShocks((current) => [
      ...current.filter((item) => item.market !== market),
      { market, shock },
    ]);
  }

  async function handleCreatePolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!portfolioId) {
      return;
    }
    const markets = allowedMarkets
      .split(",")
      .map((market) => market.trim().toUpperCase())
      .filter(Boolean);
    const percentages = [
      minCashPercent,
      maxCashPercent,
      maxPositionPercent,
      maxTurnoverPercent,
      policyMinTradePercent,
    ].map(Number);
    if (
      markets.length === 0 ||
      percentages.some(
        (value) => !Number.isFinite(value) || value < 0 || value > 100,
      )
    ) {
      notify({ message: "请填写有效的允许市场和政策百分比。", variant: "error" });
      return;
    }
    if (percentages[0] > percentages[1] || percentages[2] <= 0) {
      notify({
        message: "最低现金不能高于最高现金，且单一证券上限必须大于 0%。",
        variant: "error",
      });
      return;
    }
    if (Boolean(benchmarkMarket.trim()) !== Boolean(benchmarkSymbol.trim())) {
      notify({ message: "绩效基准必须同时填写市场和证券代码。", variant: "error" });
      return;
    }
    const selectedCosts = markets.map((market) => costProfileForMarket(market));
    const costValues = selectedCosts.flatMap((profile) => [
      profile.commission_bps,
      profile.min_commission,
      profile.commission_per_unit ?? "0",
      profile.max_commission ?? "0",
      profile.buy_tax_bps,
      profile.sell_tax_bps,
      profile.slippage_bps,
    ]);
    if (
      costValues.some(
        (value) => !Number.isFinite(Number(value)) || Number(value) < 0,
      )
    ) {
      notify({ message: "请填写有效且非负的交易成本参数。", variant: "error" });
      return;
    }
    if (
      selectedCosts.some((profile) => {
        const maximum = Number(profile.max_commission ?? "0");
        return maximum > 0 && maximum < Number(profile.min_commission);
      })
    ) {
      notify({ message: "单笔佣金上限不能低于最低佣金。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const policy = await createInvestmentPolicy(accessToken, {
        portfolio_id: portfolioId,
        name: policyName.trim(),
        effective_from: overview.context.trade_date,
        allowed_markets: markets,
        min_cash_weight: String(percentages[0] / 100),
        max_cash_weight: String(percentages[1] / 100),
        max_position_weight: String(percentages[2] / 100),
        max_turnover: String(percentages[3] / 100),
        min_trade_weight: String(percentages[4] / 100),
        benchmark_market: benchmarkMarket.trim().toUpperCase() || null,
        benchmark_symbol: benchmarkSymbol.trim().toUpperCase() || null,
        transaction_costs: selectedCosts,
        rationale: "由再平衡工作台维护的组合级风险与交易成本边界。",
      });
      await loadRebalanceData();
      notify({ message: `投资政策 v${policy.version} 已生效。`, variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "投资政策保存失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleCreateRiskBudget(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!portfolioId) {
      return;
    }
    const maxStress = Number(maxStressLossPercent);
    const maxPositionStress = Number(maxPositionStressPercent);
    const maxVolatility = Number(maxAnnualizedVolatilityPercent);
    const maxDailyVar = Number(maxDailyVarPercent);
    const maxHhi = Number(maxConcentrationHhiPercent);
    const maxIndustryWeight = Number(maxIndustryWeightPercent);
    const maxCurrencyWeight = Number(maxCurrencyWeightPercent);
    const factorMaxAgeDays = Number(factorExposureMaxAgeDays);
    const liquidityDays = Number(liquidityLookbackDays);
    const maxParticipation = Number(maxDailyParticipationPercent);
    const exitDays = Number(maxPositionExitDays);
    const selectedShocks = editableMarkets.map((market) => shockForMarket(market));
    const factorCodes = factorLimitDrafts.map((item) => item.factorCode);
    const normalizedFactorLimits: FactorLimit[] = factorLimitDrafts.map((item) => {
      const scale = factorDefinition(item.factorCode, factorCatalog)?.scale ?? 1;
      return {
        factor_code: item.factorCode,
        minimum:
          item.minimumValue.trim() === ""
            ? null
            : String(Number(item.minimumValue) / scale),
        maximum:
          item.maximumValue.trim() === ""
            ? null
            : String(Number(item.maximumValue) / scale),
      };
    });
    const invalidFactorLimit = factorLimitDrafts.find((item) => {
      const minimum =
        item.minimumValue.trim() === "" ? null : Number(item.minimumValue);
      const maximum =
        item.maximumValue.trim() === "" ? null : Number(item.maximumValue);
      const maximumAbsoluteValue =
        factorDefinition(item.factorCode, factorCatalog)?.scale === 1
          ? 10
          : 1000;
      return (
        !factorCatalog.some((definition) => definition.code === item.factorCode) ||
        (minimum === null && maximum === null) ||
        (minimum !== null &&
          (!Number.isFinite(minimum) ||
            minimum < -maximumAbsoluteValue ||
            minimum > maximumAbsoluteValue)) ||
        (maximum !== null &&
          (!Number.isFinite(maximum) ||
            maximum < -maximumAbsoluteValue ||
            maximum > maximumAbsoluteValue)) ||
        (minimum !== null && maximum !== null && minimum >= maximum)
      );
    });
    if (
      factorLimitDrafts.length === 0 ||
      new Set(factorCodes).size !== factorCodes.length ||
      invalidFactorLimit
    ) {
      notify({
        message: "因子限制不能重复，且每项至少需要一个有效的上下限。",
        variant: "error",
      });
      return;
    }
    if (
      !Number.isFinite(maxStress) ||
      !Number.isFinite(maxPositionStress) ||
      maxStress <= 0 ||
      maxStress > 100 ||
      maxPositionStress <= 0 ||
      maxPositionStress > 100 ||
      !Number.isFinite(maxVolatility) ||
      maxVolatility <= 0 ||
      maxVolatility > 200 ||
      !Number.isFinite(maxDailyVar) ||
      maxDailyVar <= 0 ||
      maxDailyVar > 100 ||
      !Number.isFinite(maxHhi) ||
      maxHhi <= 0 ||
      maxHhi > 100 ||
      !Number.isFinite(maxIndustryWeight) ||
      maxIndustryWeight <= 0 ||
      maxIndustryWeight > 100 ||
      !Number.isFinite(maxCurrencyWeight) ||
      maxCurrencyWeight <= 0 ||
      maxCurrencyWeight > 100 ||
      !Number.isInteger(factorMaxAgeDays) ||
      factorMaxAgeDays < 0 ||
      factorMaxAgeDays > 31 ||
      !Number.isInteger(liquidityDays) ||
      liquidityDays < 10 ||
      liquidityDays > 120 ||
      !Number.isFinite(maxParticipation) ||
      maxParticipation <= 0 ||
      maxParticipation > 100 ||
      !Number.isFinite(exitDays) ||
      exitDays <= 0 ||
      exitDays > 60 ||
      selectedShocks.some(
        (item) =>
          !Number.isFinite(Number(item.shock)) ||
          Number(item.shock) >= 0 ||
          Number(item.shock) < -1,
      )
    ) {
      notify({ message: "请填写有效的压力损失上限和负向市场冲击。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const budget = await createRiskBudget(accessToken, {
        portfolio_id: portfolioId,
        name: riskBudgetName.trim(),
        effective_from: overview.context.trade_date,
        max_portfolio_stress_loss: String(maxStress / 100),
        max_position_stress_contribution: String(maxPositionStress / 100),
        enforce_covariance_risk: enforceCovarianceRisk,
        max_annualized_volatility: String(maxVolatility / 100),
        max_daily_var_ratio: String(maxDailyVar / 100),
        max_concentration_hhi: String(maxHhi / 100),
        enforce_exposure_limits: enforceExposureLimits,
        max_industry_weight: String(maxIndustryWeight / 100),
        max_currency_weight: String(maxCurrencyWeight / 100),
        industry_classification_scheme: industryClassificationScheme,
        enforce_factor_limits: enforceFactorLimits,
        factor_model_code: factorModelCode,
        factor_exposure_max_age_days: factorMaxAgeDays,
        factor_limits: normalizedFactorLimits,
        enforce_liquidity: enforceLiquidity,
        liquidity_lookback_days: liquidityDays,
        max_daily_participation: String(maxParticipation / 100),
        max_position_exit_days: String(exitDays),
        market_shocks: selectedShocks,
        rationale: "用确定性市场冲击约束个人组合的压力损失与集中贡献。",
      });
      await loadRebalanceData();
      notify({ message: `风险预算 v${budget.version} 已生效。`, variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "风险预算保存失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleCreateTarget(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!portfolioId) {
      notify({ message: "请先选择投资组合。", variant: "error" });
      return;
    }
    const validAllocations = allocations.filter(
      (allocation) =>
        allocation.market.trim() &&
        allocation.symbol.trim() &&
        Number(allocation.weightPercent) > 0,
    );
    const validSleeves = strategySleeves.filter(
      (sleeve) =>
        sleeve.strategyVersionId &&
        Number(sleeve.allocationWeightPercent) > 0,
    );
    if (
      !name.trim() ||
      (targetSourceMode === "manual" && validAllocations.length === 0) ||
      (targetSourceMode === "multi_strategy" && validSleeves.length < 2)
    ) {
      notify({ message: "请填写目标名称和至少一个有效证券权重。", variant: "error" });
      return;
    }
    if (Math.abs(totalWeightPercent - 100) > 0.000001) {
      notify({ message: `目标权重合计必须为 100%，当前为 ${totalWeightPercent}% 。`, variant: "error" });
      return;
    }
    if (activePolicy) {
      const cashWeight = Number(cashWeightPercent) / 100;
      if (
        cashWeight < Number(activePolicy.min_cash_weight) ||
        cashWeight > Number(activePolicy.max_cash_weight)
      ) {
        notify({ message: "现金目标超出当前投资政策范围。", variant: "error" });
        return;
      }
      const policyAllocations =
        targetSourceMode === "manual"
          ? validAllocations
          : validSleeves.flatMap((sleeve) => sleeve.positions);
      const invalidAllocation = policyAllocations.find(
        (allocation) =>
          !activePolicy.allowed_markets.includes(
            allocation.market.trim().toUpperCase(),
          ) ||
          (targetSourceMode === "manual" &&
            Number(allocation.weightPercent) / 100 >
              Number(activePolicy.max_position_weight)),
      );
      if (invalidAllocation) {
        notify({
          message: `${invalidAllocation.symbol} 的市场或目标权重不符合当前投资政策。`,
          variant: "error",
        });
        return;
      }
    }
    if (targetSourceMode === "multi_strategy") {
      const invalidSleeve = validSleeves.find((sleeve) => {
        const validPositions = sleeve.positions.filter(
          (position) =>
            position.market.trim() &&
            position.symbol.trim() &&
            Number(position.weightPercent) > 0,
        );
        const positionTotal = validPositions.reduce(
          (sum, position) => sum + Number(position.weightPercent),
          0,
        );
        return (
          validPositions.length === 0 ||
          Math.abs(positionTotal - 100) > 0.000001
        );
      });
      if (invalidSleeve) {
        notify({
          message: "每个策略袖套内的证券权重合计必须为 100%。",
          variant: "error",
        });
        return;
      }
    }

    setIsSubmitting(true);
    try {
      const commonTarget = {
        portfolio_id: portfolioId,
        name: name.trim(),
        as_of: overview.context.trade_date,
        cash_target_weight: String(Number(cashWeightPercent) / 100),
        rationale: rationale.trim() || null,
      };
      const target =
        targetSourceMode === "manual"
          ? await createTargetPortfolio(accessToken, {
              ...commonTarget,
              source_type: "manual",
              positions: validAllocations.map((allocation) => ({
                market: allocation.market.trim().toUpperCase(),
                symbol: allocation.symbol.trim().toUpperCase(),
                target_weight: String(
                  Number(allocation.weightPercent) / 100,
                ),
              })),
            })
          : await createMultiStrategyTarget(accessToken, {
              ...commonTarget,
              sleeves: validSleeves.map((sleeve) => ({
                strategy_version_id: sleeve.strategyVersionId,
                allocation_weight: String(
                  Number(sleeve.allocationWeightPercent) / 100,
                ),
                positions: sleeve.positions
                  .filter(
                    (position) =>
                      position.market.trim() &&
                      position.symbol.trim() &&
                      Number(position.weightPercent) > 0,
                  )
                  .map((position) => ({
                    market: position.market.trim().toUpperCase(),
                    symbol: position.symbol.trim().toUpperCase(),
                    instrument_weight: String(
                      Number(position.weightPercent) / 100,
                    ),
                  })),
              })),
            });
      await loadRebalanceData(target.id);
      notify({ message: `目标组合 v${target.version} 已保存。`, variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "目标组合保存失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleCalculate() {
    if (!selectedTarget || selectedAccountIds.length === 0) {
      notify({ message: "请先选择目标组合和至少一个执行账户。", variant: "error" });
      return;
    }
    const threshold = Number(minTradeWeightPercent);
    if (!Number.isFinite(threshold) || threshold < 0 || threshold > 100) {
      notify({ message: "最小调仓阈值必须在 0% 到 100% 之间。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const proposal = await calculateRebalanceProposal(accessToken, selectedTarget.id, {
        account_id: selectedAccountIds[0],
        account_ids: selectedAccountIds,
        min_trade_weight: String(threshold / 100),
        expires_in_days: 7,
      });
      await loadRebalanceData(selectedTarget.id, proposal.id);
      notify({ message: "再平衡建议已计算，请逐项审查。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "再平衡建议计算失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleGenerateTargetRiskSnapshot() {
    if (!selectedTarget || !portfolioId) {
      notify({ message: "请先选择目标组合。", variant: "error" });
      return;
    }
    if (selectedAccountIds.length === 0) {
      notify({ message: "请先选择至少一个风险与执行账户。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const snapshot = await createRiskSnapshot(accessToken, {
        portfolio_id: portfolioId,
        target_portfolio_id: selectedTarget.id,
        account_ids: selectedAccountIds,
        as_of: selectedTarget.as_of,
        lookback_days: 252,
        minimum_observations: 120,
      });
      setTargetRiskSnapshot(snapshot);
      notify({
        message:
          snapshot.status === "ready"
            ? "目标专属风险快照已生成，可计算再平衡建议。"
            : "风险快照存在数据警告，不能用于自动风险门禁。",
        variant: snapshot.status === "ready" ? "success" : "info",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "目标风险快照生成失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleCreateFxPlan(
    requirement: RebalanceFxRequirementRead,
  ) {
    if (!selectedProposal) {
      return;
    }
    setIsSubmitting(true);
    try {
      const plan = await createRebalanceFxConversionPlan(
        accessToken,
        selectedProposal.id,
        requirement.id,
        {
          reason: `为再平衡补足 ${requirement.destination_currency} 结算现金。`,
          idempotency_key: `rebalance-fx-plan-${requirement.id}`,
        },
      );
      await loadRebalanceData(selectedTargetId, selectedProposal.id);
      notify({
        message: `换汇计划已生成：预计换入 ${formatMoney(
          plan.estimated_destination_credit,
        )} ${plan.destination_currency}。请核对后批准。`,
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "换汇计划生成失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleApproveFxPlan(plan: FxConversionPlanRead) {
    if (!portfolioId) {
      return;
    }
    setIsSubmitting(true);
    try {
      const approvedPlan = await approveFxConversionPlan(
        accessToken,
        portfolioId,
        plan.id,
        {
        expected_version: plan.review_version,
        reason: "已在再平衡工作台核对账户、汇率证据和保守成本。",
        },
      );
      await loadRebalanceData(selectedTargetId, selectedProposalId);
      notify({
        message:
          approvedPlan.execution_mode === "broker"
            ? "换汇计划已批准，资金尚未预占；请确认后提交至券商。"
            : "换汇计划已批准，资金尚未扣减；请继续执行模拟结算。",
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "换汇计划批准失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleExecuteFxPlan(plan: FxConversionPlanRead) {
    if (!portfolioId) {
      return;
    }
    setIsSubmitting(true);
    try {
      if (plan.execution_mode === "broker") {
        await submitBrokerFxConversionPlan(
          accessToken,
          portfolioId,
          plan.id,
          {
            expected_version: plan.review_version,
            idempotency_key: `rebalance-broker-fx-${plan.id}`,
          },
        );
      } else {
        await executeFxConversionPlan(accessToken, portfolioId, plan.id, {
          expected_version: plan.review_version,
          idempotency_key: `rebalance-fx-execution-${plan.id}`,
        });
        await onOverviewRefresh?.();
      }
      await loadRebalanceData(selectedTargetId, selectedProposalId);
      notify({
        message:
          plan.execution_mode === "broker"
            ? "换汇请求已进入 Broker Worker。资金仅被预占，待成交与 settled cash 双重核验后才会记账。"
            : "模拟换汇已原子结算。请重新计算再平衡，旧建议不会直接转单。",
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message:
          error instanceof Error
            ? error.message
            : plan.execution_mode === "broker"
              ? "券商换汇提交失败。"
              : "模拟换汇执行失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleConfirmBrokerFxPlan(plan: FxConversionPlanRead) {
    if (
      !portfolioId ||
      !plan.submission?.confirmation_id ||
      plan.submission.status !== "confirmation_required"
    ) {
      return;
    }
    setIsSubmitting(true);
    try {
      await confirmBrokerFxConversionSubmission(
        accessToken,
        portfolioId,
        plan.submission.id,
        {
          expected_version: plan.review_version,
          confirmation_id: plan.submission.confirmation_id,
          confirmed: true,
        },
      );
      await loadRebalanceData(selectedTargetId, selectedProposalId);
      notify({
        message:
          "已确认当前券商警告。Broker Worker 将继续提交；若出现新警告，系统会再次要求人工确认。",
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "券商警告确认失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleApprove() {
    if (!selectedProposal) {
      return;
    }
    setIsSubmitting(true);
    try {
      const proposal = await approveRebalanceProposal(accessToken, selectedProposal.id, {
        expected_review_version: selectedProposal.review_version,
        note: approvalNote.trim() || null,
      });
      await loadRebalanceData(selectedTargetId, proposal.id);
      notify({ message: "再平衡建议已批准，可生成订单草稿。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "再平衡建议批准失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleBatchApprove() {
    const eligibleProposals = proposals.filter(
      (proposal) =>
        selectedBatchProposalIds.includes(proposal.id) &&
        ["calculated", "review"].includes(proposal.status),
    );
    if (eligibleProposals.length < 2) {
      notify({ message: "批量审批至少需要选择两条有效建议。", variant: "error" });
      return;
    }
    const missingNote = eligibleProposals.find(
      (proposal) =>
        proposal.status === "review" &&
        !batchApprovalNotes[proposal.id]?.trim(),
    );
    if (missingNote) {
      notify({
        message: `需关注建议 ${missingNote.id.slice(0, 8)} 必须填写独立批准说明。`,
        variant: "error",
      });
      return;
    }
    setIsSubmitting(true);
    try {
      await batchApproveRebalanceProposals(accessToken, {
        items: eligibleProposals.map((proposal) => ({
          proposal_id: proposal.id,
          expected_review_version: proposal.review_version,
          note: batchApprovalNotes[proposal.id]?.trim() || null,
        })),
      });
      setSelectedBatchProposalIds([]);
      setBatchApprovalNotes({});
      await loadRebalanceData(selectedTargetId, selectedProposalId);
      notify({
        message: `${eligibleProposals.length} 条再平衡建议已原子批准。`,
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "批量审批失败，整批未生效。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleAdjust() {
    if (!selectedProposal) {
      return;
    }
    const reason = adjustmentReason.trim();
    if (!reason) {
      notify({ message: "保存建议调整前必须填写调整原因。", variant: "error" });
      return;
    }
    const changedLegs: Array<{
      leg_id: string;
      suggested_quantity: string;
    }> = [];
    for (const leg of selectedProposal.legs) {
      const quantity = adjustmentQuantities[leg.id] ?? leg.suggested_quantity;
      if (Number(quantity) === Number(leg.suggested_quantity)) {
        continue;
      }
      if (!quantity.trim() || !Number.isFinite(Number(quantity)) || Number(quantity) < 0) {
        notify({
          message: `${leg.symbol} 的调整数量必须是大于等于 0 的数字。`,
          variant: "error",
        });
        return;
      }
      changedLegs.push({ leg_id: leg.id, suggested_quantity: quantity });
    }
    if (changedLegs.length === 0) {
      notify({ message: "请先修改至少一个可执行调仓腿的数量。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const proposal = await adjustRebalanceProposal(
        accessToken,
        selectedProposal.id,
        {
          expected_review_version: selectedProposal.review_version,
          reason,
          legs: changedLegs,
        },
      );
      await loadRebalanceData(selectedTargetId, proposal.id);
      notify({ message: "建议数量已调整，费用与现金摘要已重新计算。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "再平衡建议调整失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleConvert() {
    if (!selectedProposal) {
      return;
    }
    setIsSubmitting(true);
    try {
      const proposal = await convertRebalanceProposal(accessToken, selectedProposal.id);
      await loadRebalanceData(selectedTargetId, proposal.id);
      notify({ message: "订单草稿已生成，请继续完成逐笔预检查。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "订单草稿生成失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleReject() {
    if (!selectedProposal) {
      return;
    }
    const reason = approvalNote.trim();
    if (!reason) {
      notify({ message: "拒绝建议前必须填写审查说明。", variant: "error" });
      return;
    }
    setIsSubmitting(true);
    try {
      const proposal = await rejectRebalanceProposal(accessToken, selectedProposal.id, {
        expected_review_version: selectedProposal.review_version,
        reason,
      });
      await loadRebalanceData(selectedTargetId, proposal.id);
      notify({ message: "再平衡建议已拒绝并保留原因。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "再平衡建议拒绝失败。",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  }

  if (!portfolioId) {
    return <EmptyState title="请先选择组合">目标组合和再平衡建议必须归属于明确的投资组合。</EmptyState>;
  }

  return (
    <>
      <TradingSection
        description="先定义组合级边界，再保存目标和计算建议；新版本生效后旧版本仍保留审计。"
        title="投资政策"
      >
        {activePolicy ? (
          <Card className="mb-4 bg-muted/20 shadow-none">
            <CardContent className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-semibold text-foreground">
                  {activePolicy.name} · v{activePolicy.version}
                </p>
                <StatusPill tone="ok">当前生效</StatusPill>
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-sm text-muted-foreground">
                <PolicyChip label="允许市场" value={activePolicy.allowed_markets.join(" / ")} />
                <PolicyChip
                  label="现金范围"
                  value={`${formatPercent(activePolicy.min_cash_weight)}–${formatPercent(activePolicy.max_cash_weight)}`}
                />
                <PolicyChip
                  label="单一证券上限"
                  value={formatPercent(activePolicy.max_position_weight)}
                />
                <PolicyChip
                  label="单次换手上限"
                  value={formatPercent(activePolicy.max_turnover)}
                />
                <PolicyChip
                  label="最小调仓"
                  value={formatPercent(activePolicy.min_trade_weight)}
                />
                <PolicyChip
                  label="成本模型"
                  value={`${activePolicy.transaction_costs.length} 个市场`}
                />
                <PolicyChip
                  label="绩效基准"
                  value={
                    activePolicy.benchmark_symbol
                      ? `${activePolicy.benchmark_market}:${activePolicy.benchmark_symbol}`
                      : "未配置"
                  }
                />
              </div>
              <div className="mt-2 flex flex-wrap gap-2 text-xs text-muted-foreground">
                {activePolicy.transaction_costs.map((profile) => (
                  <span
                    className="rounded-md border border-border/60 bg-background/70 px-2 py-1"
                    key={profile.market}
                  >
                    {profile.market}：佣金 {profile.commission_bps}bp / 滑点{" "}
                    {profile.slippage_bps}bp
                  </span>
                ))}
              </div>
            </CardContent>
          </Card>
        ) : (
          <Alert className="mb-4 border-warning/30 bg-warning/5">
            <AlertTitle>尚未建立投资政策</AlertTitle>
            <AlertDescription>
              可直接保存下方默认边界；若先保存目标，服务端也会建立同一套个人中低频默认政策。
            </AlertDescription>
          </Alert>
        )}
        <form onSubmit={(event) => void handleCreatePolicy(event)}>
          <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            <Field className="xl:col-span-2">
              <FieldLabel htmlFor="investment-policy-name">政策名称</FieldLabel>
              <Input
                id="investment-policy-name"
                onChange={(event) => setPolicyName(event.target.value)}
                value={policyName}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="investment-policy-markets">允许市场</FieldLabel>
              <Input
                id="investment-policy-markets"
                onChange={(event) => setAllowedMarkets(event.target.value)}
                placeholder="CN,HK,US"
                value={allowedMarkets}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="investment-policy-min-cash">最低现金（%）</FieldLabel>
              <Input
                id="investment-policy-min-cash"
                inputMode="decimal"
                onChange={(event) => setMinCashPercent(event.target.value)}
                value={minCashPercent}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="investment-policy-max-cash">最高现金（%）</FieldLabel>
              <Input
                id="investment-policy-max-cash"
                inputMode="decimal"
                onChange={(event) => setMaxCashPercent(event.target.value)}
                value={maxCashPercent}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="investment-policy-max-position">
                单一证券上限（%）
              </FieldLabel>
              <Input
                id="investment-policy-max-position"
                inputMode="decimal"
                onChange={(event) => setMaxPositionPercent(event.target.value)}
                value={maxPositionPercent}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="investment-policy-max-turnover">
                单次换手上限（%）
              </FieldLabel>
              <Input
                id="investment-policy-max-turnover"
                inputMode="decimal"
                onChange={(event) => setMaxTurnoverPercent(event.target.value)}
                value={maxTurnoverPercent}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="investment-policy-min-trade">
                最小调仓权重（%）
              </FieldLabel>
              <Input
                id="investment-policy-min-trade"
                inputMode="decimal"
                onChange={(event) => setPolicyMinTradePercent(event.target.value)}
                value={policyMinTradePercent}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="investment-policy-benchmark-market">
                基准市场
              </FieldLabel>
              <Input
                id="investment-policy-benchmark-market"
                onChange={(event) => setBenchmarkMarket(event.target.value)}
                placeholder="CN"
                value={benchmarkMarket}
              />
            </Field>
            <Field className="xl:col-span-2">
              <FieldLabel htmlFor="investment-policy-benchmark-symbol">
                绩效基准证券
              </FieldLabel>
              <Input
                id="investment-policy-benchmark-symbol"
                onChange={(event) => setBenchmarkSymbol(event.target.value)}
                placeholder="例如 000300.SH；留空表示暂不比较基准"
                value={benchmarkSymbol}
              />
            </Field>
          </FieldGroup>
          <div className="mt-4">
            <div className="mb-2 flex flex-wrap items-end justify-between gap-2">
              <div>
                <p className="text-sm font-medium text-foreground">交易成本估算</p>
                <p className="text-xs text-muted-foreground">
                  1bp = 0.01%。佣金按券商合同维护；监管费用按市场规则逐项计算并随政策版本冻结，实盘成交仍以券商账单为准。
                </p>
              </div>
              <Button
                onClick={() =>
                  setTransactionCosts(
                    DEFAULT_TRANSACTION_COSTS.map((profile) => ({ ...profile })),
                  )
                }
                size="sm"
                type="button"
                variant="ghost"
              >
                恢复市场默认估算
              </Button>
            </div>
            <div className="grid gap-3 xl:grid-cols-3">
              {editableMarkets.map((market) => {
                const profile = costProfileForMarket(market);
                return (
                  <Card className="bg-muted/20 shadow-none" key={market}>
                    <CardContent className="p-4">
                      <div className="mb-3 flex items-center justify-between">
                        <p className="font-semibold text-foreground">{market}</p>
                        <StatusPill tone="neutral">市场成本</StatusPill>
                      </div>
                      <FieldGroup className="grid gap-3 sm:grid-cols-2">
                        <Field>
                          <FieldLabel htmlFor={`cost-${market}-commission`}>
                            佣金（bp）
                          </FieldLabel>
                          <Input
                            id={`cost-${market}-commission`}
                            inputMode="decimal"
                            onChange={(event) =>
                              updateTransactionCost(market, {
                                commission_bps: event.target.value,
                              })
                            }
                            value={profile.commission_bps}
                          />
                        </Field>
                        <Field>
                          <FieldLabel htmlFor={`cost-${market}-minimum`}>
                            最低佣金
                          </FieldLabel>
                          <Input
                            id={`cost-${market}-minimum`}
                            inputMode="decimal"
                            onChange={(event) =>
                              updateTransactionCost(market, {
                                min_commission: event.target.value,
                              })
                            }
                            value={profile.min_commission}
                          />
                        </Field>
                        <Field>
                          <FieldLabel htmlFor={`cost-${market}-per-unit`}>
                            每股佣金
                          </FieldLabel>
                          <Input
                            id={`cost-${market}-per-unit`}
                            inputMode="decimal"
                            onChange={(event) =>
                              updateTransactionCost(market, {
                                commission_per_unit: event.target.value,
                              })
                            }
                            value={profile.commission_per_unit ?? "0"}
                          />
                        </Field>
                        <Field>
                          <FieldLabel htmlFor={`cost-${market}-maximum`}>
                            单笔佣金上限
                          </FieldLabel>
                          <Input
                            id={`cost-${market}-maximum`}
                            inputMode="decimal"
                            onChange={(event) =>
                              updateTransactionCost(market, {
                                max_commission: event.target.value,
                              })
                            }
                            value={profile.max_commission ?? "0"}
                          />
                        </Field>
                        {profile.model_version !== "transaction-cost-v2" ? (
                          <>
                            <Field>
                              <FieldLabel htmlFor={`cost-${market}-buy-tax`}>
                                买入合并税费（bp）
                              </FieldLabel>
                              <Input
                                id={`cost-${market}-buy-tax`}
                                inputMode="decimal"
                                onChange={(event) =>
                                  updateTransactionCost(market, {
                                    buy_tax_bps: event.target.value,
                                  })
                                }
                                value={profile.buy_tax_bps}
                              />
                            </Field>
                            <Field>
                              <FieldLabel htmlFor={`cost-${market}-sell-tax`}>
                                卖出合并税费（bp）
                              </FieldLabel>
                              <Input
                                id={`cost-${market}-sell-tax`}
                                inputMode="decimal"
                                onChange={(event) =>
                                  updateTransactionCost(market, {
                                    sell_tax_bps: event.target.value,
                                  })
                                }
                                value={profile.sell_tax_bps}
                              />
                            </Field>
                          </>
                        ) : null}
                        <Field className="sm:col-span-2">
                          <FieldLabel htmlFor={`cost-${market}-slippage`}>
                            保守滑点（bp）
                          </FieldLabel>
                          <Input
                            id={`cost-${market}-slippage`}
                            inputMode="decimal"
                            onChange={(event) =>
                              updateTransactionCost(market, {
                                slippage_bps: event.target.value,
                              })
                            }
                            value={profile.slippage_bps}
                          />
                        </Field>
                      </FieldGroup>
                      {profile.model_version === "transaction-cost-v2" ? (
                        <div className="mt-4 border-t border-border pt-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <p className="text-xs font-medium text-foreground">
                              监管费用组件
                            </p>
                            <span className="text-xs text-muted-foreground">
                              {profile.currency} · 规则核验{" "}
                              {profile.source_as_of ?? "待核验"}
                            </span>
                          </div>
                          <dl className="mt-2 grid gap-2">
                            {(profile.fee_components ?? []).map((component) => (
                              <div
                                className="flex items-start justify-between gap-3 text-xs"
                                key={component.code}
                              >
                                <dt className="text-muted-foreground">
                                  {component.name} ·{" "}
                                  {component.sides
                                    .map((side) => (side === "buy" ? "买" : "卖"))
                                    .join("/")}
                                </dt>
                                <dd className="text-right text-foreground">
                                  {component.basis === "notional"
                                    ? `${component.rate}bp`
                                    : `${component.rate}/股`}
                                  {component.maximum !== "0"
                                    ? ` · 上限 ${component.maximum}`
                                    : ""}
                                  {component.rounding_mode === "ceiling"
                                    ? ` · 向上取整至 ${component.rounding_increment}`
                                    : ""}
                                </dd>
                              </div>
                            ))}
                          </dl>
                        </div>
                      ) : (
                        <p className="mt-3 text-xs text-muted-foreground">
                          当前为兼容 v1 合并税率；点击“恢复市场默认估算”可升级为逐项费用规则。
                        </p>
                      )}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          </div>
          <div className="mt-3 flex justify-end">
            <Button disabled={isSubmitting} type="submit" variant="outline">
              保存政策新版本
            </Button>
          </div>
        </form>
      </TradingSection>

      <TradingSection
        description="用压力、协方差、流动性、行业/币种与点时因子暴露约束目标；新版本会使旧目标失效。"
        title="风险预算"
      >
        {activeRiskBudget ? (
          <Card className="mb-4 bg-muted/20 shadow-none">
            <CardContent className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-semibold text-foreground">
                  {activeRiskBudget.name} · v{activeRiskBudget.version}
                </p>
                <StatusPill tone="ok">当前生效</StatusPill>
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-sm text-muted-foreground">
                <PolicyChip
                  label="组合压力损失上限"
                  value={formatPercent(activeRiskBudget.max_portfolio_stress_loss)}
                />
                <PolicyChip
                  label="单票压力贡献上限"
                  value={formatPercent(
                    activeRiskBudget.max_position_stress_contribution,
                  )}
                />
                <PolicyChip
                  label="协方差门禁"
                  value={
                    activeRiskBudget.enforce_covariance_risk
                      ? `启用 · 波动率 ${formatPercent(
                          activeRiskBudget.max_annualized_volatility,
                        )}`
                      : "未启用"
                  }
                />
                <PolicyChip
                  label="流动性门禁"
                  value={
                    activeRiskBudget.enforce_liquidity
                      ? `${activeRiskBudget.liquidity_lookback_days} 日 · 退出 ≤ ${Number(
                          activeRiskBudget.max_position_exit_days,
                        )} 天`
                      : "未启用"
                  }
                />
                <PolicyChip
                  label="行业/币种门禁"
                  value={
                    activeRiskBudget.enforce_exposure_limits
                      ? `${activeRiskBudget.industry_classification_scheme} · 行业 ≤ ${formatPercent(
                          activeRiskBudget.max_industry_weight,
                        )} · 币种 ≤ ${formatPercent(
                          activeRiskBudget.max_currency_weight,
                        )}`
                      : "未启用"
                    }
                />
                <PolicyChip
                  label="因子门禁"
                  value={
                    activeRiskBudget.enforce_factor_limits
                      ? activeRiskBudget.factor_limits
                          .map((item) => {
                            const bounds = [
                              item.minimum === null
                                ? null
                                : `≥ ${formatFactorBound(
                                    item.factor_code,
                                    item.minimum,
                                    activeRiskFactorCatalog,
                                  )}`,
                              item.maximum === null
                                ? null
                                : `≤ ${formatFactorBound(
                                    item.factor_code,
                                    item.maximum,
                                    activeRiskFactorCatalog,
                                  )}`,
                            ].filter(Boolean);
                            return `${factorLabel(
                              item.factor_code,
                              activeRiskFactorCatalog,
                            )} ${bounds.join(
                              " / ",
                            )}`;
                          })
                          .join(" · ")
                      : "未启用"
                  }
                />
                {activeRiskBudget.market_shocks.map((shock) => (
                  <PolicyChip
                    key={shock.market}
                    label={`${shock.market} 情景`}
                    value={formatPercent(shock.shock)}
                  />
                ))}
              </div>
            </CardContent>
          </Card>
        ) : (
          <Alert className="mb-4 border-warning/30 bg-warning/5">
            <AlertTitle>尚未建立风险预算</AlertTitle>
            <AlertDescription>
              可保存下方默认压力情景；若先保存目标，服务端也会建立同一套默认预算。
            </AlertDescription>
          </Alert>
        )}
        <form onSubmit={(event) => void handleCreateRiskBudget(event)}>
          <FieldGroup className="grid gap-3 md:grid-cols-3">
            <Field>
              <FieldLabel htmlFor="risk-budget-name">预算名称</FieldLabel>
              <Input
                id="risk-budget-name"
                onChange={(event) => setRiskBudgetName(event.target.value)}
                value={riskBudgetName}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="risk-budget-max-loss">
                组合压力损失上限（%）
              </FieldLabel>
              <Input
                id="risk-budget-max-loss"
                inputMode="decimal"
                onChange={(event) => setMaxStressLossPercent(event.target.value)}
                value={maxStressLossPercent}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="risk-budget-max-position">
                单票压力贡献上限（%）
              </FieldLabel>
              <Input
                id="risk-budget-max-position"
                inputMode="decimal"
                onChange={(event) => setMaxPositionStressPercent(event.target.value)}
                value={maxPositionStressPercent}
              />
            </Field>
          </FieldGroup>
          <div className="mt-4 grid gap-3 lg:grid-cols-2 xl:grid-cols-4">
            <Card className="bg-muted/10 shadow-none">
              <CardContent className="flex flex-col gap-3 p-4">
                <div className="flex items-start gap-3 text-sm">
                  <Checkbox
                    checked={enforceCovarianceRisk}
                    id="risk-budget-covariance"
                    onCheckedChange={(checked) =>
                      setEnforceCovarianceRisk(checked === true)
                    }
                  />
                  <div>
                    <FieldLabel className="cursor-pointer" htmlFor="risk-budget-covariance">
                      启用协方差风险硬门禁
                    </FieldLabel>
                    <p className="mt-1 text-muted-foreground">
                      要求目标专属的当日 Ledoit–Wolf 风险快照，并在审批与转单时复核。
                    </p>
                  </div>
                </div>
                <FieldGroup className="grid gap-3 sm:grid-cols-3">
                  <Field>
                    <FieldLabel htmlFor="risk-budget-max-volatility">
                      年化波动率上限（%）
                    </FieldLabel>
                    <Input
                      id="risk-budget-max-volatility"
                      inputMode="decimal"
                      onChange={(event) =>
                        setMaxAnnualizedVolatilityPercent(event.target.value)
                      }
                      value={maxAnnualizedVolatilityPercent}
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="risk-budget-max-var">
                      单日 VaR 上限（%）
                    </FieldLabel>
                    <Input
                      id="risk-budget-max-var"
                      inputMode="decimal"
                      onChange={(event) => setMaxDailyVarPercent(event.target.value)}
                      value={maxDailyVarPercent}
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="risk-budget-max-hhi">
                      集中度 HHI 上限（%）
                    </FieldLabel>
                    <Input
                      id="risk-budget-max-hhi"
                      inputMode="decimal"
                      onChange={(event) =>
                        setMaxConcentrationHhiPercent(event.target.value)
                      }
                      value={maxConcentrationHhiPercent}
                    />
                  </Field>
                </FieldGroup>
              </CardContent>
            </Card>
            <Card className="bg-muted/10 shadow-none">
              <CardContent className="flex flex-col gap-3 p-4">
                <div className="flex items-start gap-3 text-sm">
                  <Checkbox
                    checked={enforceLiquidity}
                    id="risk-budget-liquidity"
                    onCheckedChange={(checked) => setEnforceLiquidity(checked === true)}
                  />
                  <div>
                    <FieldLabel className="cursor-pointer" htmlFor="risk-budget-liquidity">
                      启用流动性退出硬门禁
                    </FieldLabel>
                    <p className="mt-1 text-muted-foreground">
                      按历史平均成交量限制参与率，并阻止无法在期限内退出的持仓。
                    </p>
                  </div>
                </div>
                <FieldGroup className="grid gap-3 sm:grid-cols-3">
                  <Field>
                    <FieldLabel htmlFor="risk-budget-liquidity-window">
                      回看交易日
                    </FieldLabel>
                    <Input
                      id="risk-budget-liquidity-window"
                      inputMode="numeric"
                      onChange={(event) => setLiquidityLookbackDays(event.target.value)}
                      value={liquidityLookbackDays}
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="risk-budget-participation">
                      成交量参与率（%）
                    </FieldLabel>
                    <Input
                      id="risk-budget-participation"
                      inputMode="decimal"
                      onChange={(event) =>
                        setMaxDailyParticipationPercent(event.target.value)
                      }
                      value={maxDailyParticipationPercent}
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="risk-budget-exit-days">
                      最大退出天数
                    </FieldLabel>
                    <Input
                      id="risk-budget-exit-days"
                      inputMode="decimal"
                      onChange={(event) => setMaxPositionExitDays(event.target.value)}
                      value={maxPositionExitDays}
                    />
                  </Field>
                </FieldGroup>
              </CardContent>
            </Card>
            <Card className="bg-muted/10 shadow-none">
              <CardContent className="flex flex-col gap-3 p-4">
                <div className="flex items-start gap-3 text-sm">
                  <Checkbox
                    checked={enforceExposureLimits}
                    id="risk-budget-exposure-limits"
                    onCheckedChange={(checked) =>
                      setEnforceExposureLimits(checked === true)
                    }
                  />
                  <div>
                    <FieldLabel className="cursor-pointer" htmlFor="risk-budget-exposure-limits">
                      启用行业与币种硬门禁
                    </FieldLabel>
                    <p className="mt-1 text-muted-foreground">
                      行业使用截至目标日可知的正式一级分类；ETF 优先使用七日内正式
                      每日组合持仓，其次使用稳定 index_code 的同源指数代理；PCF
                      仅作申赎证据，缺失合格证据时失败关闭。
                    </p>
                  </div>
                </div>
                <FieldGroup className="grid gap-3 sm:grid-cols-3">
                  <Field>
                    <FieldLabel htmlFor="risk-budget-industry-scheme">
                      行业分类体系
                    </FieldLabel>
                    <Select
                      onValueChange={setIndustryClassificationScheme}
                      value={industryClassificationScheme}
                    >
                      <SelectTrigger id="risk-budget-industry-scheme">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem value="TUSHARE_INDUSTRY">
                            TuShare 行业
                          </SelectItem>
                          <SelectItem value="SW">申万行业</SelectItem>
                          <SelectItem value="GICS">
                            GICS（需正式数据）
                          </SelectItem>
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="risk-budget-max-industry">
                      单一行业上限（%）
                    </FieldLabel>
                    <Input
                      id="risk-budget-max-industry"
                      inputMode="decimal"
                      onChange={(event) =>
                        setMaxIndustryWeightPercent(event.target.value)
                      }
                      value={maxIndustryWeightPercent}
                    />
                  </Field>
                  <Field>
                    <FieldLabel htmlFor="risk-budget-max-currency">
                      单一币种上限（%）
                    </FieldLabel>
                    <Input
                      id="risk-budget-max-currency"
                      inputMode="decimal"
                      onChange={(event) =>
                        setMaxCurrencyWeightPercent(event.target.value)
                      }
                      value={maxCurrencyWeightPercent}
                    />
                  </Field>
                </FieldGroup>
              </CardContent>
            </Card>
            <Card className="bg-muted/10 shadow-none">
              <CardContent className="flex flex-col gap-3 p-4">
                <div className="flex items-start gap-3 text-sm">
                  <Checkbox
                    checked={enforceFactorLimits}
                    id="risk-budget-factor-limits"
                    onCheckedChange={(checked) =>
                      setEnforceFactorLimits(checked === true)
                    }
                  />
                  <div>
                    <FieldLabel className="cursor-pointer" htmlFor="risk-budget-factor-limits">
                      启用因子暴露硬门禁
                    </FieldLabel>
                    <p className="mt-1 text-muted-foreground">
                      可使用内置价格风险模型，或研究工作台批准并发布的横截面 zscore 模型。
                    </p>
                  </div>
                </div>
                <Field>
                  <FieldLabel htmlFor="risk-budget-factor-model">
                    因子模型
                  </FieldLabel>
                  <Select
                    onValueChange={(modelCode) => {
                      const nextCatalog = factorCatalogForModel(
                        modelCode,
                        factorModelReleases,
                      );
                      setFactorModelCode(modelCode);
                      setFactorLimitDrafts(
                        defaultFactorLimitDrafts(nextCatalog),
                      );
                    }}
                    value={factorModelCode}
                  >
                    <SelectTrigger id="risk-budget-factor-model">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectItem value="WEALTHQUANT_STYLE_RISK_V2">
                          内置价格风格与市场 Beta
                        </SelectItem>
                        {factorModelCode === "WEALTHQUANT_PRICE_STYLE_V1" ? (
                          <SelectItem value="WEALTHQUANT_PRICE_STYLE_V1">
                            历史价格风格 V1（仅重放）
                          </SelectItem>
                        ) : null}
                        {factorModelReleases.map((release) => (
                          <SelectItem
                            key={release.id}
                            value={release.model_code}
                          >
                            {release.name} · {release.version} ·{" "}
                            {release.as_of}
                          </SelectItem>
                        ))}
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </Field>
                {enforceFactorLimits &&
                factorLimitDrafts.some(
                  (item) => item.factorCode === "market_beta_252d",
                ) &&
                !activePolicy?.benchmark_instrument_id ? (
                  <Alert className="border-warning/30 bg-warning/5">
                    <AlertTitle>市场 Beta 尚无正式基准</AlertTitle>
                    <AlertDescription>
                      请先在投资政策填写并保存基准市场和证券代码，否则保存目标时会失败关闭。
                    </AlertDescription>
                  </Alert>
                ) : null}
                <FieldGroup className="flex flex-col gap-3">
                  {factorLimitDrafts.map((draft) => {
                    const label = factorLabel(draft.factorCode, factorCatalog);
                    const unitLabel =
                      factorDefinition(draft.factorCode, factorCatalog)
                        ?.unitLabel ?? "值";
                    return (
                      <Card className="shadow-none" key={draft.id}>
                        <CardContent className="flex flex-col gap-3 p-3">
                          <div className="flex items-end gap-2">
                            <Field className="min-w-0 flex-1">
                              <FieldLabel htmlFor={`factor-code-${draft.id}`}>
                                因子
                              </FieldLabel>
                              <Select
                                onValueChange={(factorCode) => {
                                  const replacement = factorLimitDraft(
                                    factorCode,
                                    factorCatalog,
                                  );
                                  setFactorLimitDrafts((current) =>
                                    current.map((item) =>
                                      item.id === draft.id
                                        ? { ...replacement, id: item.id }
                                        : item,
                                    ),
                                  );
                                }}
                                value={draft.factorCode}
                              >
                                <SelectTrigger id={`factor-code-${draft.id}`}>
                                  <SelectValue />
                                </SelectTrigger>
                                <SelectContent>
                                  <SelectGroup>
                                    {factorCatalog.map((item) => (
                                      <SelectItem key={item.code} value={item.code}>
                                        {item.label}
                                      </SelectItem>
                                    ))}
                                  </SelectGroup>
                                </SelectContent>
                              </Select>
                            </Field>
                            <Button
                              aria-label={`删除 ${label} 限制`}
                              disabled={factorLimitDrafts.length === 1}
                              onClick={() =>
                                setFactorLimitDrafts((current) =>
                                  current.filter((item) => item.id !== draft.id),
                                )
                              }
                              size="icon"
                              type="button"
                              variant="ghost"
                            >
                              <Trash2 className="size-4" />
                            </Button>
                          </div>
                          <FieldGroup className="grid gap-2 sm:grid-cols-2">
                            <Field>
                              <FieldLabel htmlFor={`factor-min-${draft.id}`}>
                                {label}下限（{unitLabel}）
                              </FieldLabel>
                              <Input
                                id={`factor-min-${draft.id}`}
                                inputMode="decimal"
                                onChange={(event) =>
                                  setFactorLimitDrafts((current) =>
                                    current.map((item) =>
                                      item.id === draft.id
                                        ? {
                                            ...item,
                                            minimumValue: event.target.value,
                                          }
                                        : item,
                                    ),
                                  )
                                }
                                placeholder="不限制"
                                value={draft.minimumValue}
                              />
                            </Field>
                            <Field>
                              <FieldLabel htmlFor={`factor-max-${draft.id}`}>
                                {label}上限（{unitLabel}）
                              </FieldLabel>
                              <Input
                                id={`factor-max-${draft.id}`}
                                inputMode="decimal"
                                onChange={(event) =>
                                  setFactorLimitDrafts((current) =>
                                    current.map((item) =>
                                      item.id === draft.id
                                        ? {
                                            ...item,
                                            maximumValue: event.target.value,
                                          }
                                        : item,
                                    ),
                                  )
                                }
                                placeholder="不限制"
                                value={draft.maximumValue}
                              />
                            </Field>
                          </FieldGroup>
                        </CardContent>
                      </Card>
                    );
                  })}
                  <div className="flex items-end gap-2">
                    <Field className="flex-1">
                      <FieldLabel htmlFor="risk-budget-factor-max-age">
                        最大陈旧天数
                      </FieldLabel>
                      <Input
                        id="risk-budget-factor-max-age"
                        inputMode="numeric"
                        onChange={(event) =>
                          setFactorExposureMaxAgeDays(event.target.value)
                        }
                        value={factorExposureMaxAgeDays}
                      />
                    </Field>
                    <Button
                      disabled={factorLimitDrafts.length >= factorCatalog.length}
                      onClick={() => {
                        const used = new Set(
                          factorLimitDrafts.map((item) => item.factorCode),
                        );
                        const next = factorCatalog.find(
                          (item) => !used.has(item.code),
                        );
                        if (next) {
                          setFactorLimitDrafts((current) => [
                            ...current,
                            factorLimitDraft(next.code, factorCatalog),
                          ]);
                        }
                      }}
                      type="button"
                      variant="outline"
                    >
                      <Plus className="size-4" />
                      添加限制
                    </Button>
                  </div>
                </FieldGroup>
                <p className="text-xs text-muted-foreground">
                  模型：{factorModelCode}
                </p>
              </CardContent>
            </Card>
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-3">
            {editableMarkets.map((market) => {
              const shock = shockForMarket(market);
              return (
                <Field key={market}>
                  <FieldLabel htmlFor={`risk-budget-shock-${market}`}>
                    {market} 压力冲击（%）
                  </FieldLabel>
                  <Input
                    id={`risk-budget-shock-${market}`}
                    inputMode="decimal"
                    onChange={(event) =>
                      updateMarketShock(
                        market,
                        event.target.value === ""
                          ? ""
                          : String(Number(event.target.value) / 100),
                      )
                    }
                    value={
                      shock.shock === "" ? "" : String(Number(shock.shock) * 100)
                    }
                  />
                </Field>
              );
            })}
          </div>
          <div className="mt-3 flex flex-wrap justify-end gap-2">
            <Button
              onClick={() =>
                setMarketShocks(
                  DEFAULT_MARKET_SHOCKS.map((shock) => ({ ...shock })),
                )
              }
              type="button"
              variant="ghost"
            >
              恢复默认压力情景
            </Button>
            <Button disabled={isSubmitting} type="submit" variant="outline">
              保存风险预算新版本
            </Button>
          </div>
        </form>
      </TradingSection>

      <TradingSection
        description="保存不可变的目标权重版本；建议先从当前持仓载入，再做有意图的调整。"
        title="目标组合"
      >
        <form className="flex flex-col gap-4" onSubmit={(event) => void handleCreateTarget(event)}>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <FieldGroup className="grid flex-1 gap-3 md:grid-cols-[0.9fr_1.1fr_0.7fr_1.4fr]">
              <Field>
                <FieldLabel htmlFor="rebalance-target-source">目标来源</FieldLabel>
                <Select
                  onValueChange={(value) =>
                    setTargetSourceMode(value as "manual" | "multi_strategy")
                  }
                  value={targetSourceMode}
                >
                  <SelectTrigger id="rebalance-target-source">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="manual">手工目标权重</SelectItem>
                      <SelectItem value="multi_strategy">
                        多策略资金袖套
                      </SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="rebalance-target-name">目标名称</FieldLabel>
                <Input
                  id="rebalance-target-name"
                  onChange={(event) => setName(event.target.value)}
                  value={name}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="rebalance-cash-weight">现金权重（%）</FieldLabel>
                <Input
                  id="rebalance-cash-weight"
                  inputMode="decimal"
                  onChange={(event) => setCashWeightPercent(event.target.value)}
                  value={cashWeightPercent}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="rebalance-rationale">调整理由</FieldLabel>
                <Input
                  id="rebalance-rationale"
                  onChange={(event) => setRationale(event.target.value)}
                  placeholder="例如：降低集中度，恢复战略资产配置"
                  value={rationale}
                />
              </Field>
            </FieldGroup>
            {targetSourceMode === "manual" ? (
              <Button onClick={importCurrentPositions} type="button" variant="outline">
                从当前持仓载入
              </Button>
            ) : null}
          </div>

          {targetSourceMode === "manual" ? (
            <div className="flex flex-col gap-2">
              {allocations.map((allocation) => (
              <div
                className="grid gap-2 md:grid-cols-[0.7fr_1.2fr_0.8fr_auto] md:items-end"
                key={allocation.id}
              >
                <Field>
                  <FieldLabel htmlFor={`rebalance-market-${allocation.id}`}>市场</FieldLabel>
                  <Input
                    id={`rebalance-market-${allocation.id}`}
                    onChange={(event) =>
                      updateAllocation(allocation.id, { market: event.target.value })
                    }
                    value={allocation.market}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor={`rebalance-symbol-${allocation.id}`}>证券代码</FieldLabel>
                  <Input
                    id={`rebalance-symbol-${allocation.id}`}
                    onChange={(event) =>
                      updateAllocation(allocation.id, { symbol: event.target.value })
                    }
                    value={allocation.symbol}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor={`rebalance-weight-${allocation.id}`}>目标权重（%）</FieldLabel>
                  <Input
                    id={`rebalance-weight-${allocation.id}`}
                    inputMode="decimal"
                    onChange={(event) =>
                      updateAllocation(allocation.id, { weightPercent: event.target.value })
                    }
                    value={allocation.weightPercent}
                  />
                </Field>
                <Button
                  aria-label={`删除 ${allocation.symbol || "空白"} 配置`}
                  disabled={allocations.length === 1}
                  onClick={() =>
                    setAllocations((current) =>
                      current.filter((item) => item.id !== allocation.id),
                    )
                  }
                  size="icon"
                  type="button"
                  variant="ghost"
                >
                  <Trash2 className="size-4" />
                </Button>
              </div>
              ))}
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              <Alert className="border-primary/20 bg-primary/5">
                <AlertTitle>按资金袖套隔离策略职责</AlertTitle>
                <AlertDescription>
                  现金与各袖套资金合计 100%；每个袖套内部证券权重也必须合计
                  100%。系统会合并重叠证券，同时保留每个策略版本的贡献。
                </AlertDescription>
              </Alert>
              {strategySleeves.map((sleeve, sleeveIndex) => {
                const sleevePositionTotal = sleeve.positions.reduce(
                  (sum, position) =>
                    sum + Number(position.weightPercent || 0),
                  0,
                );
                return (
                  <Card className="bg-muted/20 shadow-none" key={sleeve.id}>
                    <CardContent className="flex flex-col gap-3 p-4">
                      <div className="grid gap-3 md:grid-cols-[1.3fr_0.7fr_auto] md:items-end">
                        <Field>
                          <FieldLabel htmlFor={`strategy-sleeve-version-${sleeve.id}`}>
                            策略版本
                          </FieldLabel>
                          <Select
                            onValueChange={(value) =>
                              updateStrategySleeve(sleeve.id, {
                                strategyVersionId: value,
                              })
                            }
                            value={sleeve.strategyVersionId}
                          >
                            <SelectTrigger
                              id={`strategy-sleeve-version-${sleeve.id}`}
                            >
                              <SelectValue placeholder="选择当前启用策略" />
                            </SelectTrigger>
                            <SelectContent>
                              <SelectGroup>
                                {strategies
                                  .filter(
                                    (strategy) =>
                                      strategy.is_active &&
                                      strategy.current_version?.is_active,
                                  )
                                  .map((strategy) => (
                                    <SelectItem
                                      key={strategy.current_version?.id}
                                      value={strategy.current_version?.id ?? ""}
                                    >
                                      {strategy.name} ·{" "}
                                      {strategy.current_version?.version}
                                    </SelectItem>
                                  ))}
                              </SelectGroup>
                            </SelectContent>
                          </Select>
                        </Field>
                        <Field>
                          <FieldLabel htmlFor={`strategy-sleeve-weight-${sleeve.id}`}>
                            袖套资金（%）
                          </FieldLabel>
                          <Input
                            id={`strategy-sleeve-weight-${sleeve.id}`}
                            inputMode="decimal"
                            onChange={(event) =>
                              updateStrategySleeve(sleeve.id, {
                                allocationWeightPercent: event.target.value,
                              })
                            }
                            value={sleeve.allocationWeightPercent}
                          />
                        </Field>
                        <Button
                          aria-label={`删除策略袖套 ${sleeveIndex + 1}`}
                          disabled={strategySleeves.length <= 2}
                          onClick={() =>
                            setStrategySleeves((current) =>
                              current.filter((item) => item.id !== sleeve.id),
                            )
                          }
                          size="icon"
                          type="button"
                          variant="ghost"
                        >
                          <Trash2 className="size-4" />
                        </Button>
                      </div>
                      {sleeve.positions.map((position) => (
                        <div
                          className="grid gap-2 md:grid-cols-[0.7fr_1.2fr_0.8fr_auto] md:items-end"
                          key={position.id}
                        >
                          <Field>
                            <FieldLabel htmlFor={`sleeve-market-${position.id}`}>
                              市场
                            </FieldLabel>
                            <Input
                              id={`sleeve-market-${position.id}`}
                              onChange={(event) =>
                                updateSleevePosition(
                                  sleeve.id,
                                  position.id,
                                  { market: event.target.value },
                                )
                              }
                              value={position.market}
                            />
                          </Field>
                          <Field>
                            <FieldLabel htmlFor={`sleeve-symbol-${position.id}`}>
                              证券代码
                            </FieldLabel>
                            <Input
                              id={`sleeve-symbol-${position.id}`}
                              onChange={(event) =>
                                updateSleevePosition(
                                  sleeve.id,
                                  position.id,
                                  { symbol: event.target.value },
                                )
                              }
                              value={position.symbol}
                            />
                          </Field>
                          <Field>
                            <FieldLabel htmlFor={`sleeve-position-weight-${position.id}`}>
                              袖套内权重（%）
                            </FieldLabel>
                            <Input
                              id={`sleeve-position-weight-${position.id}`}
                              inputMode="decimal"
                              onChange={(event) =>
                                updateSleevePosition(
                                  sleeve.id,
                                  position.id,
                                  { weightPercent: event.target.value },
                                )
                              }
                              value={position.weightPercent}
                            />
                          </Field>
                          <Button
                            aria-label={`删除袖套证券 ${position.symbol || "空白"}`}
                            disabled={sleeve.positions.length === 1}
                            onClick={() =>
                              setStrategySleeves((current) =>
                                current.map((item) =>
                                  item.id === sleeve.id
                                    ? {
                                        ...item,
                                        positions: item.positions.filter(
                                          (candidate) =>
                                            candidate.id !== position.id,
                                        ),
                                      }
                                    : item,
                                ),
                              )
                            }
                            size="icon"
                            type="button"
                            variant="ghost"
                          >
                            <Trash2 className="size-4" />
                          </Button>
                        </div>
                      ))}
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <Button
                          onClick={() =>
                            setStrategySleeves((current) =>
                              current.map((item) =>
                                item.id === sleeve.id
                                  ? {
                                      ...item,
                                      positions: [
                                        ...item.positions,
                                        emptyAllocation(),
                                      ],
                                    }
                                  : item,
                              ),
                            )
                          }
                          type="button"
                          variant="ghost"
                        >
                          <Plus className="mr-2 size-4" />
                          添加袖套证券
                        </Button>
                        <StatusPill
                          tone={
                            Math.abs(sleevePositionTotal - 100) <= 0.000001
                              ? "ok"
                              : "degraded"
                          }
                        >
                          袖套内合计 {sleevePositionTotal.toFixed(4)}%
                        </StatusPill>
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            {targetSourceMode === "manual" ? (
              <Button
                onClick={() =>
                  setAllocations((current) => [...current, emptyAllocation()])
                }
                type="button"
                variant="outline"
              >
                <Plus className="mr-2 size-4" />
                添加证券
              </Button>
            ) : (
              <Button
                onClick={() =>
                  setStrategySleeves((current) => [
                    ...current,
                    emptyStrategySleeve(),
                  ])
                }
                type="button"
                variant="outline"
              >
                <Plus className="mr-2 size-4" />
                添加策略袖套
              </Button>
            )}
            <div className="flex flex-wrap items-center gap-3">
              <StatusPill tone={Math.abs(totalWeightPercent - 100) <= 0.000001 ? "ok" : "degraded"}>
                权重合计 {totalWeightPercent.toFixed(4)}%
              </StatusPill>
              <Button disabled={isSubmitting} type="submit">
                保存目标版本
              </Button>
            </div>
          </div>
        </form>
      </TradingSection>

      <TradingSection
        description="将目标权重与当前账户权益比较，并按最小交易单位、可卖数量和现金储备生成建议。"
        title="计算与审查"
      >
        {isLoading ? <LoadingState>正在加载目标组合与建议...</LoadingState> : null}
        {!isLoading && targets.length === 0 ? (
          <EmptyState title="尚无目标组合">先保存一个目标组合版本，再计算再平衡建议。</EmptyState>
        ) : null}
        {targets.length > 0 ? (
          <div className="flex flex-col gap-4">
            <FieldGroup className="grid gap-3 md:grid-cols-[1.4fr_0.7fr_auto_auto] md:items-end">
              <Field>
                <FieldLabel htmlFor="rebalance-target-version">目标版本</FieldLabel>
                <Select
                  onValueChange={(value) => {
                    setSelectedTargetId(value);
                    setSelectedProposalId(
                      proposals.find((proposal) => proposal.target_portfolio_id === value)?.id ?? "",
                    );
                  }}
                  value={selectedTargetId}
                >
                  <SelectTrigger aria-label="目标版本" id="rebalance-target-version">
                    <SelectValue placeholder="选择目标组合" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {targets.map((target) => (
                        <SelectItem
                          disabled={target.status !== "active"}
                          key={target.id}
                          value={target.id}
                        >
                          {target.name} · v{target.version} · {target.as_of}
                          {target.status === "active" ? "" : " · 已失效"}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="rebalance-min-trade-weight">最小调仓阈值（%）</FieldLabel>
                <Input
                  id="rebalance-min-trade-weight"
                  inputMode="decimal"
                  onChange={(event) => setMinTradeWeightPercent(event.target.value)}
                  value={minTradeWeightPercent}
                />
              </Field>
              <Button
                disabled={
                  isSubmitting ||
                  !selectedTarget ||
                  selectedTarget.status !== "active"
                }
                onClick={() => void handleGenerateTargetRiskSnapshot()}
                type="button"
                variant="outline"
              >
                生成目标风险快照
              </Button>
              <Button
                disabled={
                  isSubmitting ||
                  selectedAccountIds.length === 0 ||
                  !selectedTarget ||
                  selectedTarget.status !== "active"
                }
                onClick={() => void handleCalculate()}
                type="button"
              >
                计算再平衡建议
              </Button>
            </FieldGroup>
            <Field>
              <FieldLabel htmlFor="rebalance-account-allocation">
                风险与执行账户
              </FieldLabel>
              <div
                className="grid gap-2 md:grid-cols-2 xl:grid-cols-3"
                id="rebalance-account-allocation"
              >
                {compatibleAccounts.map((candidate) => {
                  const checkboxId = `rebalance-account-${candidate.id}`;
                  const checked = selectedAccountIds.includes(candidate.id);
                  return (
                    <Card
                      className={checked ? "border-primary/40 bg-primary/5 shadow-none" : "shadow-none"}
                      key={candidate.id}
                    >
                      <CardContent className="flex items-start gap-3 p-3">
                        <Checkbox
                          checked={checked}
                          id={checkboxId}
                          onCheckedChange={(nextChecked) =>
                            setSelectedAccountIds((current) =>
                              nextChecked === true
                                ? [...new Set([...current, candidate.id])]
                                : current.filter((id) => id !== candidate.id),
                            )
                          }
                        />
                        <div className="min-w-0">
                          <FieldLabel className="cursor-pointer" htmlFor={checkboxId}>
                            {candidate.name}
                          </FieldLabel>
                          <p className="mt-1 text-xs text-muted-foreground">
                            {candidate.currency} · 可用现金{" "}
                            {formatMoney(candidate.available_cash)}
                          </p>
                        </div>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            </Field>
            {new Set(compatibleAccounts.map((candidate) => candidate.currency)).size >
            1 ? (
              <Alert className="border-primary/20 bg-primary/5">
                <AlertTitle>已启用跨币种资金检查</AlertTitle>
                <AlertDescription>
                  系统按组合基准币种统一估值，但每笔证券交易只使用同结算币种账户。
                  目标币种现金不足时会生成显式换汇需求，结算后必须重新计算建议。
                </AlertDescription>
              </Alert>
            ) : null}
            {selectedAccountIds.length === 0 ? (
              <Alert className="border-warning/30 bg-warning/5">
                <AlertTitle>至少选择一个账户</AlertTitle>
                <AlertDescription>
                  风险快照与再平衡建议必须使用同一组账户，才能冻结可复核的现金和持仓证据。
                </AlertDescription>
              </Alert>
            ) : null}
            {selectedTarget && selectedTarget.status !== "active" ? (
              <Alert className="border-warning/30 bg-warning/5">
                <AlertTitle>目标版本已失效</AlertTitle>
                <AlertDescription>
                  投资政策、风险预算或目标已有新版本，请在上方确认权重后保存新的目标版本。
                </AlertDescription>
              </Alert>
            ) : null}
            {selectedTarget ? (
              <TargetSnapshot
                policy={
                  policies.find(
                    (policy) => policy.id === selectedTarget.investment_policy_id,
                  ) ?? null
                }
                riskBudget={selectedTargetRiskBudget}
                factorCatalog={selectedTargetFactorCatalog}
                target={selectedTarget}
              />
            ) : null}
            {targetRiskSnapshot ? (
              <TargetRiskSnapshotCard
                factorCatalog={selectedTargetFactorCatalog}
                snapshot={targetRiskSnapshot}
              />
            ) : null}
            {selectedTarget ? (
              <TradingOptimizationPanel
                accessToken={accessToken}
                investmentPolicy={
                  policies.find(
                    (policy) =>
                      policy.id === selectedTarget.investment_policy_id,
                  ) ?? null
                }
                onAdopted={async (targetPortfolioId) => {
                  setTargetRiskSnapshot(null);
                  await loadRebalanceData(targetPortfolioId);
                  await onOverviewRefresh?.();
                }}
                portfolioId={portfolioId}
                riskBudget={selectedTargetRiskBudget}
                riskSnapshot={targetRiskSnapshot}
                target={selectedTarget}
              />
            ) : null}
            {selectedProposal ? (
              <>
              {proposals.filter((proposal) =>
                ["calculated", "review"].includes(proposal.status),
              ).length >= 2 ? (
                <BatchApprovalPanel
                  isSubmitting={isSubmitting}
                  notes={batchApprovalNotes}
                  onApprove={() => void handleBatchApprove()}
                  onNoteChange={(proposalId, note) =>
                    setBatchApprovalNotes((current) => ({
                      ...current,
                      [proposalId]: note,
                    }))
                  }
                  onSelectionChange={(proposalId, selected) =>
                    setSelectedBatchProposalIds((current) =>
                      selected
                        ? [...new Set([...current, proposalId])]
                        : current.filter((id) => id !== proposalId),
                    )
                  }
                  proposals={proposals.filter((proposal) =>
                    ["calculated", "review"].includes(proposal.status),
                  )}
                  selectedIds={selectedBatchProposalIds}
                />
              ) : null}
              <ProposalReview
                adjustmentQuantities={adjustmentQuantities}
                adjustmentReason={adjustmentReason}
                approvalNote={approvalNote}
                fxPlans={fxPlans}
                isSubmitting={isSubmitting}
                onAdjust={() => void handleAdjust()}
                onAdjustmentQuantityChange={(legId, value) =>
                  setAdjustmentQuantities((current) => ({
                    ...current,
                    [legId]: value,
                  }))
                }
                onAdjustmentReasonChange={setAdjustmentReason}
                onApprovalNoteChange={setApprovalNote}
                onApprove={() => void handleApprove()}
                onApproveFxPlan={(plan) => void handleApproveFxPlan(plan)}
                onCreateFxPlan={(requirement) =>
                  void handleCreateFxPlan(requirement)
                }
                onConvert={() => void handleConvert()}
                onConfirmBrokerFxPlan={(plan) =>
                  void handleConfirmBrokerFxPlan(plan)
                }
                onExecuteFxPlan={(plan) => void handleExecuteFxPlan(plan)}
                onRecalculate={() => void handleCalculate()}
                onReject={() => void handleReject()}
                accountNames={accountNames}
                proposal={selectedProposal}
              />
              </>
            ) : null}
          </div>
        ) : null}
      </TradingSection>
    </>
  );
}

function TargetSnapshot({
  target,
  policy,
  riskBudget,
  factorCatalog,
}: {
  target: TargetPortfolioRead;
  policy: InvestmentPolicyRead | null;
  riskBudget: RiskBudgetRead | null;
  factorCatalog: FactorCatalogDefinition[];
}) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="font-semibold text-foreground">
            {target.name} · v{target.version}
          </p>
          <div className="flex flex-wrap gap-2">
            <StatusPill tone={target.status === "active" ? "ok" : "degraded"}>
              {targetStatusText(target.status)}
            </StatusPill>
            {policy ? (
              <StatusPill tone="neutral">政策 v{policy.version}</StatusPill>
            ) : (
              <StatusPill tone="degraded">旧目标未绑定政策</StatusPill>
            )}
            {riskBudget ? (
              <StatusPill tone="neutral">风险预算 v{riskBudget.version}</StatusPill>
            ) : (
              <StatusPill tone="degraded">旧目标未绑定风险预算</StatusPill>
            )}
            <StatusPill tone="neutral">现金 {formatPercent(target.cash_target_weight)}</StatusPill>
          </div>
        </div>
        <p className="mt-1 text-sm text-muted-foreground">
          目标日 {target.as_of} · {target.rationale || "未填写调整理由"}
        </p>
        <div className="mt-3 flex flex-wrap gap-2 text-sm text-muted-foreground">
          {target.positions.map((position) => (
            <span
              className="rounded-md border border-border/70 bg-background px-2 py-1"
              key={position.id}
            >
              {position.symbol} {formatPercent(position.target_weight)}
              <span className="ml-1 text-xs">
                · {formatIndustryExposure(position)} ·{" "}
                {position.currency ?? "币种未知"}
              </span>
              {position.strategy_contributions.length > 0 ? (
                <span className="ml-1 text-xs">
                  ·{" "}
                  {position.strategy_contributions
                    .map(
                      (item) =>
                        `${item.strategy_code} ${formatPercent(item.contribution_weight)}`,
                    )
                    .join(" + ")}
                  </span>
              ) : null}
              {position.factor_exposures.length > 0 ? (
                <span className="ml-1 text-xs">
                  ·{" "}
                  {position.factor_exposures
                    .map((item) => {
                      const definition = factorDefinition(
                        item.factor_code,
                        factorCatalog,
                      );
                      const formatted =
                        definition?.scale === 100
                          ? formatPercent(item.exposure)
                          : `${Number(item.exposure).toFixed(2)}${definition?.unitLabel ?? ""}`;
                      return `${factorLabel(
                        item.factor_code,
                        factorCatalog,
                      )} ${formatted}`;
                    })
                    .join(" · ")}
                </span>
              ) : null}
            </span>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function TargetRiskSnapshotCard({
  snapshot,
  factorCatalog,
}: {
  snapshot: RiskSnapshotRead;
  factorCatalog: FactorCatalogDefinition[];
}) {
  const factorRiskStatus = snapshot.factor_risk_status ?? "not_applicable";
  const targetHistoricalTail = snapshot.historical_tail_risk?.target;
  const contributions = [...(snapshot.factor_contributions ?? [])].sort(
    (left, right) =>
      Math.abs(right.variance_contribution) -
      Math.abs(left.variance_contribution),
  );
  const specificContributions = [
    ...(snapshot.specific_contributions ?? []),
  ]
    .sort(
      (left, right) =>
        right.specific_variance_contribution -
        left.specific_variance_contribution,
    )
    .slice(0, 5);
  const factorStatusText =
    factorRiskStatus === "ready"
      ? "因子风险就绪"
      : factorRiskStatus === "insufficient"
        ? "因子收益历史不足"
        : "未配置研究因子模型";
  return (
    <Card className="border-primary/20 bg-primary/5 shadow-none">
      <CardContent className="flex flex-col gap-4 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-semibold text-foreground">目标风险快照</p>
              <StatusPill
                tone={
                  factorRiskStatus === "ready"
                    ? "ok"
                    : factorRiskStatus === "insufficient"
                      ? "degraded"
                      : "neutral"
                }
              >
                {factorStatusText}
              </StatusPill>
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              {snapshot.as_of} · {snapshot.model_version} · 输入哈希{" "}
              {snapshot.input_hash.slice(0, 12)}…
            </p>
          </div>
          {snapshot.factor_model_code ? (
            <Badge variant="outline">{snapshot.factor_model_code}</Badge>
          ) : null}
        </div>
        {targetHistoricalTail ? (
          <Card className="border-warning/25 bg-warning/5 shadow-none">
            <CardContent className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-semibold text-foreground">
                  目标权重历史尾部
                </p>
                <Badge variant="outline">
                  {targetHistoricalTail.tail_observation_count} 个尾部观测
                </Badge>
              </div>
              <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                <Metric
                  label="目标历史 VaR 95%"
                  value={formatMoney(targetHistoricalTail.historical_var_95)}
                />
                <Metric
                  label="目标历史 ES 95%"
                  value={formatMoney(
                    targetHistoricalTail.historical_expected_shortfall_95,
                  )}
                />
                <Metric
                  label={`最差单日 · ${targetHistoricalTail.worst_date}`}
                  value={`${formatPercent(targetHistoricalTail.worst_daily_return)} · ${formatMoney(targetHistoricalTail.worst_daily_loss)}`}
                />
                <Metric
                  label={`${targetHistoricalTail.drawdown_peak_date} 至 ${targetHistoricalTail.drawdown_trough_date}`}
                  value={`回撤 ${formatPercent(targetHistoricalTail.maximum_drawdown)} · ${formatMoney(targetHistoricalTail.maximum_drawdown_loss)}`}
                />
              </div>
              <p className="mt-3 text-xs leading-5 text-muted-foreground">
                使用与协方差相同的点时复权及 FX 收益矩阵，以固定目标权重逐日重放。
                单日 VaR 风险预算按正态与历史模拟 95% VaR 的较大值保守检查。
              </p>
            </CardContent>
          </Card>
        ) : (
          <Alert>
            <AlertTitle>该目标快照缺少历史尾部证据</AlertTitle>
            <AlertDescription>
              这是升级前保存的风险快照。重新生成后可核对目标历史 VaR、ES、
              最差日和历史回撤。
            </AlertDescription>
          </Alert>
        )}
        {factorRiskStatus === "ready" ? (
          <div className="flex flex-wrap gap-2">
            <StatusPill
              tone={
                snapshot.factor_industry_control_status === "ready"
                  ? "ok"
                  : "degraded"
              }
            >
              {snapshot.factor_industry_control_status === "ready"
                ? "行业控制已启用"
                : "行业控制不足"}
            </StatusPill>
            {Object.entries(
              snapshot.factor_categorical_control_statuses ?? {},
            )
              .filter(([controlCode]) => controlCode !== "industry")
              .map(([controlCode, status]) => (
                <StatusPill
                  key={controlCode}
                  tone={
                    status === "ready"
                      ? "ok"
                      : status === "not_applicable"
                        ? "neutral"
                        : "degraded"
                  }
                >
                  {factorControlLabel(controlCode)} ·{" "}
                  {status === "ready"
                    ? "已启用"
                    : status === "not_applicable"
                      ? "单一类别"
                      : "证据不足"}
                </StatusPill>
              ))}
            <StatusPill
              tone={
                snapshot.specific_risk_status === "ready"
                  ? "ok"
                  : "degraded"
              }
            >
              {snapshot.specific_risk_status === "ready"
                ? "特异风险已覆盖"
                : "特异风险覆盖不足"}
            </StatusPill>
            {snapshot.factor_regression_weight_scheme ? (
              <Badge variant="outline">
                加权回归 · {snapshot.factor_regression_weight_scheme}
              </Badge>
            ) : null}
          </div>
        ) : null}
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <Metric
            label="目标资产年化波动率"
            value={
              snapshot.factor_reference_annualized_volatility == null
                ? "-"
                : formatPercent(
                    snapshot.factor_reference_annualized_volatility,
                  )
            }
          />
          <Metric
            label="因子年化波动率"
            value={
              snapshot.factor_annualized_volatility == null
                ? "-"
                : formatPercent(snapshot.factor_annualized_volatility)
            }
          />
          <Metric
            label="特异年化波动率"
            value={
              snapshot.specific_annualized_volatility == null
                ? "-"
                : formatPercent(snapshot.specific_annualized_volatility)
            }
          />
          <Metric
            label="因子 + 特异年化波动率"
            value={
              snapshot.modeled_annualized_volatility == null
                ? "-"
                : formatPercent(snapshot.modeled_annualized_volatility)
            }
          />
          <Metric
            label="模型方差/资产方差"
            value={
              snapshot.modeled_explained_variance_ratio == null
                ? "-"
                : formatPercent(snapshot.modeled_explained_variance_ratio)
            }
          />
          <Metric
            label="因子收益观测"
            value={`${snapshot.factor_return_observation_count ?? 0} 期`}
          />
        </div>
        {factorRiskStatus === "insufficient" ? (
          <Alert className="border-warning/30 bg-warning/5">
            <AlertTitle>当前只能执行因子暴露门禁</AlertTitle>
            <AlertDescription>
              正式模型仍可按 zscore 上下限约束目标，但历史收益横截面不足以估计稳定协方差。
              请让研究覆盖至少 20 个带下一交易日标签的载荷日，每个横截面至少 10 只证券后发布新版本。
            </AlertDescription>
          </Alert>
        ) : null}
        {factorRiskStatus === "ready" ? (
          <div className="grid gap-3 lg:grid-cols-2 xl:grid-cols-3">
            <Card className="bg-background shadow-none">
              <CardContent className="p-4">
                <p className="text-sm font-semibold text-foreground">
                  组合因子暴露
                </p>
                <div className="mt-3 flex flex-col gap-2">
                  {Object.entries(
                    snapshot.portfolio_factor_exposures ?? {},
                  ).map(
                    ([factorCode, exposure]) => (
                      <div
                        className="flex items-center justify-between gap-3 text-sm"
                        key={factorCode}
                      >
                        <span className="text-muted-foreground">
                          {factorLabel(factorCode, factorCatalog)}
                        </span>
                        <span className="font-medium tabular-nums text-foreground">
                          {Number(exposure).toFixed(3)}σ
                        </span>
                      </div>
                    ),
                  )}
                </div>
              </CardContent>
            </Card>
            <Card className="bg-background shadow-none">
              <CardContent className="p-4">
                <p className="text-sm font-semibold text-foreground">
                  因子方差贡献
                </p>
                <div className="mt-3 flex flex-col gap-2">
                  {contributions.map((contribution) => (
                    <div
                      className="flex items-center justify-between gap-3 text-sm"
                      key={contribution.factor_code}
                    >
                      <span className="text-muted-foreground">
                        {factorLabel(
                          contribution.factor_code,
                          factorCatalog,
                        )}
                      </span>
                      <span className="font-medium tabular-nums text-foreground">
                        {formatPercent(contribution.variance_contribution)}
                      </span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
            <Card className="bg-background shadow-none">
              <CardContent className="p-4">
                <p className="text-sm font-semibold text-foreground">
                  特异风险贡献前五
                </p>
                {specificContributions.length > 0 ? (
                  <div className="mt-3 flex flex-col gap-2">
                    {specificContributions.map((contribution) => (
                      <div
                        className="flex items-center justify-between gap-3 text-sm"
                        key={contribution.instrument_id}
                      >
                        <span className="text-muted-foreground">
                          {contribution.market}/{contribution.symbol}
                        </span>
                        <span className="font-medium tabular-nums text-foreground">
                          {formatPercent(
                            contribution.specific_variance_contribution,
                          )}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="mt-3 text-sm leading-6 text-muted-foreground">
                    当前模型尚未形成完整的逐证券特异风险历史。
                  </p>
                )}
              </CardContent>
            </Card>
          </div>
        ) : null}
        {Number(
          snapshot.modeled_explained_variance_ratio ??
            snapshot.factor_explained_variance_ratio,
        ) > 1 ? (
          <p className="text-xs leading-5 text-muted-foreground">
            模型方差高于资产协方差投影，说明当前历史窗口或横截面模型存在尺度差异；该比率用于模型诊断，
            不应解释为传统回归 R²。
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}

function BatchApprovalPanel({
  proposals,
  selectedIds,
  notes,
  isSubmitting,
  onSelectionChange,
  onNoteChange,
  onApprove,
}: {
  proposals: RebalanceProposalRead[];
  selectedIds: string[];
  notes: Record<string, string>;
  isSubmitting: boolean;
  onSelectionChange: (proposalId: string, selected: boolean) => void;
  onNoteChange: (proposalId: string, note: string) => void;
  onApprove: () => void;
}) {
  return (
    <Card className="border-primary/20 bg-primary/5 shadow-none">
      <CardContent className="flex flex-col gap-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-medium text-foreground">批量审批队列</p>
            <p className="mt-1 text-sm text-muted-foreground">
              逐项确认版本和说明；任一项失效或冲突时整批不生效。
            </p>
          </div>
          <Button
            disabled={isSubmitting || selectedIds.length < 2}
            onClick={onApprove}
            type="button"
          >
            批量批准已选 {selectedIds.length} 条
          </Button>
        </div>
        <div className="grid gap-2">
          {proposals.map((proposal) => {
            const checkboxId = `batch-proposal-${proposal.id}`;
            return (
              <div
                className="grid gap-3 rounded-md border border-border/70 bg-background p-3 lg:grid-cols-[auto_1fr_1.4fr] lg:items-center"
                key={proposal.id}
              >
                <Checkbox
                  aria-label={`选择建议 ${proposal.id.slice(0, 8)}`}
                  checked={selectedIds.includes(proposal.id)}
                  id={checkboxId}
                  onCheckedChange={(checked) =>
                    onSelectionChange(proposal.id, checked === true)
                  }
                />
                <FieldLabel className="cursor-pointer text-sm" htmlFor={checkboxId}>
                  <span className="font-medium text-foreground">
                    建议 {proposal.id.slice(0, 8)}
                  </span>
                  <span className="ml-2 text-muted-foreground">
                    {proposalStatusText(proposal.status)} · 买入{" "}
                    {formatMoney(proposal.gross_buy_amount)} · 卖出{" "}
                    {formatMoney(proposal.gross_sell_amount)} · v
                    {proposal.review_version}
                  </span>
                </FieldLabel>
                <Input
                  aria-label={`建议 ${proposal.id.slice(0, 8)} 批准说明`}
                  onChange={(event) =>
                    onNoteChange(proposal.id, event.target.value)
                  }
                  placeholder={
                    proposal.status === "review"
                      ? "必填：记录接受需关注项的原因"
                      : "可选：该建议的独立批准说明"
                  }
                  value={notes[proposal.id] ?? ""}
                />
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function brokerFxStatusText(status: string) {
  const labels: Record<string, string> = {
    pending_submission: "等待提交",
    submission_unknown: "提交结果待确认",
    confirmation_required: "等待人工确认",
    confirmation_pending: "确认处理中",
    submitted: "券商已接受",
    awaiting_settlement: "等待资金结算",
    reconciliation_required: "需要人工对账",
    settled: "已核验结算",
    failed: "券商处理失败",
  };
  return labels[status] ?? status;
}

function RebalanceFxRequirementPanel({
  requirements,
  fxPlans,
  accountNames,
  isSubmitting,
  onCreate,
  onApprove,
  onConfirm,
  onExecute,
  onRecalculate,
}: {
  requirements: RebalanceFxRequirementRead[];
  fxPlans: FxConversionPlanRead[];
  accountNames: Record<string, string>;
  isSubmitting: boolean;
  onCreate: (requirement: RebalanceFxRequirementRead) => void;
  onApprove: (plan: FxConversionPlanRead) => void;
  onConfirm: (plan: FxConversionPlanRead) => void;
  onExecute: (plan: FxConversionPlanRead) => void;
  onRecalculate: () => void;
}) {
  const allSettled = requirements.every(
    (requirement) => requirement.status === "settled",
  );
  return (
    <Card className="border-primary/25 bg-primary/5 shadow-none">
      <CardHeader className="gap-2 pb-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex size-9 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
              <ArrowRightLeft className="size-4" />
            </div>
            <div>
              <CardTitle className="text-base">先补足目标币种现金</CardTitle>
              <CardDescription className="mt-1 max-w-3xl">
                汇率、点差和费用会冻结在独立换汇计划中。模拟账户原子结算；
                券商账户会等待成交与 settled cash 双重核验。结算后须重新计算，
                旧建议不会直接转成证券订单。
              </CardDescription>
            </div>
          </div>
          {allSettled ? (
            <Button
              disabled={isSubmitting}
              onClick={onRecalculate}
              type="button"
            >
              重新计算再平衡
            </Button>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="pt-0">
        <div className="mb-3 space-y-3">
          {fxPlans
            .filter(
              (plan) =>
                plan.submission?.status === "confirmation_required" &&
                plan.submission.confirmation_id,
            )
            .map((plan) => (
              <Alert
                className="border-warning/30 bg-warning/5"
                key={plan.submission?.id}
              >
                <AlertTitle>IBKR 要求人工确认</AlertTitle>
                <AlertDescription className="mt-1 flex flex-wrap items-center justify-between gap-3">
                  <span>
                    {plan.submission?.confirmation_message ??
                      "券商返回了需要确认的换汇警告。"}
                    此确认仅适用于当前 reply ID；新警告不会被自动忽略。
                  </span>
                  <Button
                    disabled={isSubmitting}
                    onClick={() => onConfirm(plan)}
                    size="sm"
                    type="button"
                    variant="outline"
                  >
                    确认并继续
                  </Button>
                </AlertDescription>
              </Alert>
            ))}
          {fxPlans
            .filter(
              (plan) =>
                plan.submission?.status === "reconciliation_required",
            )
            .map((plan) => (
              <Alert key={plan.submission?.id} variant="destructive">
                <AlertTitle>券商换汇需要人工对账</AlertTitle>
                <AlertDescription>
                  {plan.submission?.error ??
                    "成交回报与双币种 settled cash 未能一致匹配。"}
                  系统已保留资金预占并阻断后续实盘，请先在券商对账中心处理。
                </AlertDescription>
              </Alert>
            ))}
        </div>
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>资金路径</TableHead>
                <TableHead>目标缺口</TableHead>
                <TableHead>预计来源支出</TableHead>
                <TableHead>汇率与成本</TableHead>
                <TableHead>状态</TableHead>
                <TableHead className="text-right">下一步</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {requirements.map((requirement) => {
                const plan =
                  fxPlans.find(
                    (candidate) =>
                      candidate.id === requirement.fx_conversion_plan_id,
                  ) ??
                  fxPlans.find(
                    (candidate) =>
                      candidate.rebalance_fx_requirement_id === requirement.id &&
                      candidate.status !== "cancelled",
                  ) ??
                  null;
                const sourceCashSufficient =
                  isRecord(requirement.evidence) &&
                  requirement.evidence.source_cash_sufficient !== false;
                return (
                  <TableRow key={requirement.id}>
                    <TableCell>
                      <span className="font-medium text-foreground">
                        {accountNames[requirement.source_account_id] ??
                          requirement.source_currency}
                      </span>
                      <span className="mx-2 text-muted-foreground">→</span>
                      <span className="font-medium text-foreground">
                        {accountNames[requirement.destination_account_id] ??
                          requirement.destination_currency}
                      </span>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {requirement.source_currency} →{" "}
                        {requirement.destination_currency}
                      </p>
                      {plan ? (
                        <Badge className="mt-2" variant="outline">
                          {plan.execution_mode === "broker"
                            ? `${plan.submission?.broker_type?.toUpperCase() ?? "券商"} · ${
                                plan.submission?.environment === "production"
                                  ? "实盘"
                                  : "模拟环境"
                              }`
                            : "系统模拟结算"}
                        </Badge>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      {formatMoney(requirement.required_destination_amount)}{" "}
                      {requirement.destination_currency}
                    </TableCell>
                    <TableCell>
                      {formatMoney(
                        plan?.estimated_source_debit ??
                          requirement.estimated_source_sell_amount,
                      )}{" "}
                      {requirement.source_currency}
                      {!sourceCashSufficient ? (
                        <p className="mt-1 text-xs text-destructive">
                          当前来源现金不足
                        </p>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      <span className="block">
                        {plan?.estimated_execution_rate ??
                          requirement.reference_rate}
                      </span>
                      <span className="mt-1 block text-xs text-muted-foreground">
                        {plan
                          ? `点差 ${plan.spread_bps} bps · 费用 ${formatMoney(
                              plan.fee_amount,
                            )} ${plan.source_currency}`
                          : "生成计划后冻结保守点差与费用"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <StatusPill
                        tone={
                          requirement.status === "settled"
                            ? "ok"
                            : plan?.submission?.status ===
                                "reconciliation_required" ||
                              plan?.submission?.status === "failed"
                              ? "failed"
                              : plan?.submission?.status ===
                                  "confirmation_required" ||
                                plan?.submission?.status ===
                                  "submission_unknown" ||
                                plan?.submission?.status ===
                                  "awaiting_settlement"
                                ? "degraded"
                            : plan?.status === "approved"
                              ? "degraded"
                              : "neutral"
                        }
                      >
                        {requirement.status === "settled"
                          ? "已结算"
                          : plan?.submission
                            ? brokerFxStatusText(plan.submission.status)
                          : plan?.status === "approved"
                            ? "已批准"
                            : plan?.status === "draft"
                              ? "待批准"
                              : "待建计划"}
                      </StatusPill>
                      {plan ? (
                        <p className="mt-1 text-xs text-muted-foreground">
                          {plan.submission
                            ? `预占 ${formatMoney(
                                plan.submission.reserved_source_cash,
                              )} ${plan.source_currency}`
                            : `报价有效至 ${formatDateTime(
                                plan.quote_expires_at,
                              )}`}
                        </p>
                      ) : null}
                    </TableCell>
                    <TableCell className="text-right">
                      {!plan && requirement.status === "required" ? (
                        <Button
                          disabled={isSubmitting || !sourceCashSufficient}
                          onClick={() => onCreate(requirement)}
                          size="sm"
                          type="button"
                        >
                          生成换汇计划
                        </Button>
                      ) : null}
                      {plan?.status === "draft" ? (
                        <Button
                          disabled={isSubmitting}
                          onClick={() => onApprove(plan)}
                          size="sm"
                          type="button"
                        >
                          核对并批准
                        </Button>
                      ) : null}
                      {plan?.status === "approved" ? (
                        <Button
                          disabled={isSubmitting}
                          onClick={() => onExecute(plan)}
                          size="sm"
                          type="button"
                        >
                          {plan.execution_mode === "broker"
                            ? "提交 IBKR 换汇"
                            : "执行模拟换汇"}
                        </Button>
                      ) : null}
                      {requirement.status === "settled" ? (
                        <span className="text-xs text-muted-foreground">
                          等待重新计算
                        </span>
                      ) : null}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  );
}

function ProposalReview({
  proposal,
  accountNames,
  adjustmentQuantities,
  adjustmentReason,
  approvalNote,
  fxPlans,
  isSubmitting,
  onAdjust,
  onAdjustmentQuantityChange,
  onAdjustmentReasonChange,
  onApprovalNoteChange,
  onApprove,
  onApproveFxPlan,
  onConfirmBrokerFxPlan,
  onCreateFxPlan,
  onConvert,
  onExecuteFxPlan,
  onRecalculate,
  onReject,
}: {
  proposal: RebalanceProposalRead;
  accountNames: Record<string, string>;
  adjustmentQuantities: Record<string, string>;
  adjustmentReason: string;
  approvalNote: string;
  fxPlans: FxConversionPlanRead[];
  isSubmitting: boolean;
  onAdjust: () => void;
  onAdjustmentQuantityChange: (legId: string, value: string) => void;
  onAdjustmentReasonChange: (value: string) => void;
  onApprovalNoteChange: (value: string) => void;
  onApprove: () => void;
  onApproveFxPlan: (plan: FxConversionPlanRead) => void;
  onConfirmBrokerFxPlan: (plan: FxConversionPlanRead) => void;
  onCreateFxPlan: (requirement: RebalanceFxRequirementRead) => void;
  onConvert: () => void;
  onExecuteFxPlan: (plan: FxConversionPlanRead) => void;
  onRecalculate: () => void;
  onReject: () => void;
}) {
  const riskModel = isRecord(proposal.input_snapshot.risk_model)
    ? proposal.input_snapshot.risk_model
    : null;
  const targetRisk =
    riskModel && isRecord(riskModel.target) ? riskModel.target : null;
  const proposalCurrency =
    proposal.base_currency ??
    (typeof proposal.input_snapshot.money_fields_currency === "string"
      ? proposal.input_snapshot.money_fields_currency
      : null);
  const formatProposalMoney = (value: string) =>
    `${formatMoney(value)}${proposalCurrency ? ` ${proposalCurrency}` : ""}`;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric
          label="组合账户权益"
          value={formatProposalMoney(proposal.total_equity)}
        />
        <Metric
          label="执行账户"
          value={`${proposal.account_ids?.length ?? 1} 个`}
        />
        <Metric
          label="预计买入"
          value={formatProposalMoney(proposal.gross_buy_amount)}
        />
        <Metric
          label="预计卖出"
          value={formatProposalMoney(proposal.gross_sell_amount)}
        />
        <Metric
          label="预计费用"
          value={formatProposalMoney(proposal.estimated_fee_amount)}
        />
        <Metric
          label="预计滑点"
          value={formatProposalMoney(proposal.estimated_slippage_amount)}
        />
        <Metric
          label="预计现金变化"
          value={formatProposalMoney(proposal.estimated_net_cash_change)}
        />
        <Metric
          label="当前压力损失"
          value={formatPercent(proposal.current_stress_loss)}
        />
        <Metric
          label="目标压力损失"
          value={formatPercent(proposal.target_stress_loss)}
        />
        <Metric
          label="最大单票压力贡献"
          value={formatPercent(proposal.max_position_stress_contribution)}
        />
        <Metric label="预计换手" value={formatPercent(proposal.estimated_turnover)} />
        {targetRisk ? (
          <>
            <Metric
              label="目标年化波动率"
              value={formatPercent(String(targetRisk.annualized_volatility ?? 0))}
            />
            <Metric
              label="目标单日 VaR"
              value={formatMoney(String(targetRisk.daily_var_95 ?? 0))}
            />
            <Metric
              label="目标集中度 HHI"
              value={formatPercent(String(targetRisk.concentration_hhi ?? 0))}
            />
            <Metric
              label="风险模型"
              value={String(riskModel?.model_version ?? "未绑定")}
            />
          </>
        ) : null}
        <Metric label="建议状态" value={proposalStatusText(proposal.status)} />
      </div>

      {proposal.status === "superseded" ? (
        <Alert className="border-warning/30 bg-warning/5">
          <AlertTitle>建议已失效</AlertTitle>
          <AlertDescription>
            投资政策、风险预算或目标组合已有新版本；该建议仅保留审计，不可再批准或转单。
          </AlertDescription>
        </Alert>
      ) : null}

      {proposal.status === "rejected" && proposal.rejection_reason ? (
        <Alert className="border-muted-foreground/20 bg-muted/20">
          <AlertTitle>建议已拒绝</AlertTitle>
          <AlertDescription>{proposal.rejection_reason}</AlertDescription>
        </Alert>
      ) : null}

      {proposal.status === "blocked" && proposal.blocking_reason ? (
        <Alert variant="destructive">
          <AlertTitle>建议存在阻断项</AlertTitle>
          <AlertDescription>{proposal.blocking_reason}</AlertDescription>
        </Alert>
      ) : null}

      {(proposal.fx_requirements?.length ?? 0) > 0 ? (
        <RebalanceFxRequirementPanel
          accountNames={accountNames}
          fxPlans={fxPlans}
          isSubmitting={isSubmitting}
          onApprove={onApproveFxPlan}
          onConfirm={onConfirmBrokerFxPlan}
          onCreate={onCreateFxPlan}
          onExecute={onExecuteFxPlan}
          onRecalculate={onRecalculate}
          requirements={proposal.fx_requirements ?? []}
        />
      ) : null}

      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>证券</TableHead>
              <TableHead>执行账户</TableHead>
              <TableHead>方向</TableHead>
              <TableHead>当前 → 目标</TableHead>
              <TableHead>建议数量</TableHead>
              <TableHead>参考价 → 估算成交价</TableHead>
              <TableHead>毛金额</TableHead>
              <TableHead>费用 / 滑点</TableHead>
              <TableHead>净现金影响</TableHead>
              <TableHead>状态与说明</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {proposal.legs.map((leg) => {
              const canAdjust =
                ["calculated", "review"].includes(proposal.status) &&
                ["ready", "warning"].includes(leg.recommendation_status);
              const adjustmentQuantity =
                adjustmentQuantities[leg.id] ?? leg.suggested_quantity;
              const isAdjusted =
                Number(leg.suggested_quantity) !== Number(leg.recommended_quantity);
              return (
              <TableRow key={leg.id}>
                <TableCell className="font-medium text-foreground">
                  {leg.symbol}
                  <span className="ml-1 text-xs text-muted-foreground">{leg.market}</span>
                </TableCell>
                <TableCell>
                  {leg.account_id
                    ? accountNames[leg.account_id] ?? leg.account_id.slice(0, 8)
                    : accountNames[proposal.account_id] ?? proposal.account_id.slice(0, 8)}
                </TableCell>
                <TableCell>{sideText(leg.side)}</TableCell>
                <TableCell>
                  {formatPercent(leg.current_weight)} → {formatPercent(leg.target_weight)}
                </TableCell>
                <TableCell>
                  {canAdjust ? (
                    <div className="flex min-w-40 flex-col gap-1.5">
                      <div className="flex items-center gap-1.5">
                        <Input
                          aria-label={`${leg.symbol} 调整数量`}
                          className="h-8 w-28"
                          max={leg.recommended_quantity}
                          min="0"
                          onChange={(event) =>
                            onAdjustmentQuantityChange(leg.id, event.target.value)
                          }
                          step={Math.max(leg.lot_size, 1)}
                          type="number"
                          value={adjustmentQuantity}
                        />
                        <Button
                          className="h-8 px-2"
                          onClick={() => onAdjustmentQuantityChange(leg.id, "0")}
                          type="button"
                          variant="outline"
                        >
                          跳过
                        </Button>
                      </div>
                      <span className="text-xs text-muted-foreground">
                        算法原始 {formatQuantity(leg.recommended_quantity)} · 每手{" "}
                        {leg.lot_size}
                        {isAdjusted ? " · 已人工调整" : ""}
                      </span>
                    </div>
                  ) : (
                    <>
                      {formatQuantity(leg.suggested_quantity)}
                      {isAdjusted ? (
                        <p className="text-xs text-muted-foreground">
                          算法原始 {formatQuantity(leg.recommended_quantity)}
                        </p>
                      ) : null}
                    </>
                  )}
                </TableCell>
                <TableCell>
                  {formatMoney(leg.reference_price)} →{" "}
                  {formatMoney(leg.estimated_execution_price)}
                  {leg.currency ? ` ${leg.currency}` : ""}
                </TableCell>
                <TableCell>
                  {formatMoney(leg.estimated_amount)}
                  {leg.currency ? ` ${leg.currency}` : ""}
                </TableCell>
                <TableCell>
                  <span className="block">
                    {formatMoney(leg.estimated_fee)} /{" "}
                    {formatMoney(leg.estimated_slippage)}
                  </span>
                  {(leg.estimated_fee_breakdown ?? []).some(
                    (item) => Number(item.amount) !== 0,
                  ) ? (
                    <span className="mt-1 block max-w-72 text-xs text-muted-foreground">
                      {(leg.estimated_fee_breakdown ?? [])
                        .filter((item) => Number(item.amount) !== 0)
                        .map((item) => `${item.name} ${formatMoney(item.amount)}`)
                        .join(" · ")}
                    </span>
                  ) : null}
                </TableCell>
                <TableCell>
                  {formatMoney(leg.estimated_net_cash_effect)}
                  {leg.currency ? ` ${leg.currency}` : ""}
                </TableCell>
                <TableCell>
                  <StatusPill tone={legStatusTone(leg.status)}>
                    {legStatusText(leg.status)}
                  </StatusPill>
                  {leg.reason ? (
                    <p className="mt-1 max-w-64 text-xs text-muted-foreground">{leg.reason}</p>
                  ) : null}
                  <p className="mt-1 max-w-72 text-xs text-muted-foreground">
                    {executionConstraintSummary(leg.execution_constraints)}
                  </p>
                </TableCell>
              </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>

      {["calculated", "review"].includes(proposal.status) ? (
        <Card className="border-primary/20 bg-primary/5 shadow-none">
          <CardContent className="grid gap-3 p-4 lg:grid-cols-[1fr_auto] lg:items-end">
            <Field>
              <FieldLabel htmlFor="rebalance-adjustment-reason">
                建议调整原因
              </FieldLabel>
              <Textarea
                id="rebalance-adjustment-reason"
                onChange={(event) => onAdjustmentReasonChange(event.target.value)}
                placeholder="例如：分批建仓降低冲击；本轮跳过流动性不足的证券"
                value={adjustmentReason}
              />
              <p className="text-xs text-muted-foreground">
                只能按每手下调，数量 0 表示跳过；保存后费用、滑点、现金和换手将同步重算。
              </p>
            </Field>
            <Button disabled={isSubmitting} onClick={onAdjust} type="button" variant="outline">
              保存建议调整
            </Button>
          </CardContent>
        </Card>
      ) : null}

      {proposal.adjustments.length > 0 ? (
        <div className="rounded-lg border border-border/70 bg-muted/20 p-4">
          <p className="text-sm font-medium text-foreground">人工调整记录</p>
          <div className="mt-2 flex flex-col gap-2">
            {[...proposal.adjustments].reverse().map((adjustment) => (
              <div
                className="flex flex-wrap items-baseline justify-between gap-2 text-sm"
                key={adjustment.id}
              >
                <span className="text-foreground">
                  v{adjustment.version} · {adjustment.reason}
                </span>
                <span className="text-xs text-muted-foreground">
                  {adjustment.changes.length} 个调仓腿 ·{" "}
                  {formatDateTime(adjustment.created_at)}
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className="grid gap-3 lg:grid-cols-[1fr_auto] lg:items-end">
        <Field>
          <FieldLabel htmlFor="rebalance-approval-note">审查说明</FieldLabel>
          <Textarea
            id="rebalance-approval-note"
            onChange={(event) => onApprovalNoteChange(event.target.value)}
            placeholder={
              proposal.status === "review"
                ? "存在需关注项，必须记录接受原因和后续处理方式"
                : "可选：记录本次再平衡的判断与执行边界"
            }
            value={approvalNote}
          />
        </Field>
        <div className="flex flex-wrap gap-2">
          {["calculated", "review"].includes(proposal.status) ? (
            <Button disabled={isSubmitting} onClick={onApprove} type="button">
              批准建议
            </Button>
          ) : null}
          {["calculated", "review", "blocked", "approved"].includes(
            proposal.status,
          ) ? (
            <Button
              disabled={isSubmitting}
              onClick={onReject}
              type="button"
              variant="outline"
            >
              拒绝建议
            </Button>
          ) : null}
          {proposal.status === "approved" ? (
            <Button disabled={isSubmitting} onClick={onConvert} type="button">
              生成订单草稿
            </Button>
          ) : null}
          {proposal.status === "converted" ? (
            <Button asChild>
              <Link href="/trading/plans">进入交易计划</Link>
            </Button>
          ) : null}
        </div>
      </div>
      <p className="text-xs text-muted-foreground">
        建议第 {proposal.generation} 代 · 审查版本 {proposal.review_version} · 有效期至{" "}
        {formatDateTime(proposal.expires_at)}。生成草稿后仍需逐笔预检查和人工确认。
      </p>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-4">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-1 text-lg font-semibold text-foreground">{value}</p>
      </CardContent>
    </Card>
  );
}

function PolicyChip({ label, value }: { label: string; value: string }) {
  return (
    <span className="rounded-md border border-border/70 bg-background px-2 py-1">
      {label} {value}
    </span>
  );
}

function factorControlLabel(controlCode: string) {
  return (
    {
      country: "国家/地区",
      fundamental_profitability: "盈利能力",
      fundamental_leverage: "杠杆",
    }[controlCode] ?? controlCode
  );
}

function proposalStatusText(status: string) {
  const labels: Record<string, string> = {
    approved: "已批准",
    blocked: "已阻断",
    calculated: "待审查",
    converted: "已生成草稿",
    expired: "已过期",
    review: "需关注",
    rejected: "已拒绝",
    superseded: "已失效",
  };
  return labels[status] ?? status;
}

function targetStatusText(status: string) {
  const labels: Record<string, string> = {
    active: "当前目标",
    policy_outdated: "政策已更新",
    risk_outdated: "风险预算已更新",
    superseded: "已被新版本取代",
  };
  return labels[status] ?? status;
}

function legStatusText(status: string) {
  const labels: Record<string, string> = {
    blocked: "阻断",
    converted: "已生成草稿",
    ready: "可执行",
    skipped: "无需调整",
    warning: "需关注",
  };
  return labels[status] ?? status;
}

function legStatusTone(status: string): StatusTone {
  if (status === "blocked") {
    return "failed";
  }
  if (status === "warning") {
    return "degraded";
  }
  if (status === "ready" || status === "converted") {
    return "ok";
  }
  return "neutral";
}

function executionConstraintSummary(constraints: Record<string, unknown>) {
  const valuation = isRecord(constraints.valuation) ? constraints.valuation : {};
  const calendar = isRecord(constraints.calendar) ? constraints.calendar : {};
  const rules = Array.isArray(constraints.market_rules)
    ? constraints.market_rules
    : [];
  const pending = isRecord(constraints.pending_order_netting)
    ? constraints.pending_order_netting
    : {};
  const liquidity = isRecord(constraints.liquidity) ? constraints.liquidity : null;
  const sourceLabels: Record<string, string> = {
    daily_close: "正式日线收盘价",
    missing: "缺少估值",
    position_last_price: "持仓最新价",
  };
  const calendarLabels: Record<string, string> = {
    closed: "目标日休市",
    missing: "缺少交易日历",
    open: "目标日开市",
  };
  const source = String(valuation.source ?? "missing");
  const tradeDate = valuation.trade_date ? ` ${String(valuation.trade_date)}` : "";
  const calendarStatus = String(calendar.status ?? "missing");
  const pendingBuy = Number(pending.pending_buy_quantity ?? 0);
  const pendingSell = Number(pending.pending_sell_quantity ?? 0);
  const pendingSummary =
    pendingBuy > 0 || pendingSell > 0
      ? ` · 活动订单净额：待买 ${formatQuantity(pendingBuy)} / 待卖 ${formatQuantity(pendingSell)}`
      : "";
  const liquiditySummary = liquidity
    ? ` · 流动性：${String(liquidity.sample_count ?? 0)} 日样本，退出 ${
        liquidity.position_exit_days === null
          ? "不可估算"
          : `${Number(liquidity.position_exit_days ?? 0).toFixed(2)} 天`
      }`
    : "";
  return `估值：${sourceLabels[source] ?? source}${tradeDate} · ${
    calendarLabels[calendarStatus] ?? calendarStatus
  } · 市场规则 ${rules.length} 条${pendingSummary}${liquiditySummary}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
