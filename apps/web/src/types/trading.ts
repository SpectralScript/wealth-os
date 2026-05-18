import type { BrokerStatusRead } from "./broker";
import type { DataQualityIssueRead } from "./datahub";
import type { OrderPlanRead, OrderRead, TradeRead } from "./order";
import type { PortfolioRead, PortfolioSummaryRead, PositionRead } from "./portfolio";
import type { RiskCheckResultRead } from "./risk";

export type TradingWorkspace =
  | "overview"
  | "positions"
  | "plans"
  | "execution"
  | "records"
  | "risk";

export type TradingContextRead = {
  portfolio_id: string | null;
  account_id: string | null;
  trade_date: string;
  broker_type: string;
  environment: string;
};

export type TradingAccountRead = {
  id: string;
  portfolio_id: string;
  name: string;
  account_type: string;
  currency: string;
  cash_balance: string;
  available_cash: string;
  created_at: string;
  updated_at: string;
};

export type TradingOverviewSummaryRead = {
  portfolio_count: number;
  account_count: number;
  position_count: number;
  open_order_plan_count: number;
  pending_risk_count: number;
  pass_order_plan_count: number;
  warn_order_plan_count: number;
  block_order_plan_count: number;
  submitted_order_count: number;
  filled_order_count: number;
  trade_count: number;
  risk_check_count: number;
  open_data_quality_issue_count: number;
  emergency_stop_active: boolean;
  live_trading_enabled: boolean;
};

export type TradingPendingActionRead = {
  action_type: string;
  severity: string;
  title: string;
  description: string;
  subject_type: string;
  subject_id: string | null;
};

export type TradingTimelineItemRead = {
  id: string;
  item_type: string;
  title: string;
  description: string;
  occurred_at: string;
  status: string | null;
  subject_id: string | null;
};

export type TradingOverviewRead = {
  context: TradingContextRead;
  summary: TradingOverviewSummaryRead;
  portfolios: PortfolioRead[];
  accounts: TradingAccountRead[];
  portfolio_summary: PortfolioSummaryRead | null;
  positions: PositionRead[];
  order_plans: OrderPlanRead[];
  orders: OrderRead[];
  trades: TradeRead[];
  risk_checks: RiskCheckResultRead[];
  risk_summary: Record<string, number>;
  broker_status: BrokerStatusRead;
  data_quality_issues: DataQualityIssueRead[];
  pending_actions: TradingPendingActionRead[];
  timeline: TradingTimelineItemRead[];
};

export type TradingOverviewFilters = {
  portfolioId?: string;
  accountId?: string;
  tradeDate?: string;
  brokerType?: string;
  environment?: string;
};
