import type { PortfolioSummaryRead, PositionRead } from "./portfolio";
import type { TradingOverviewSummaryRead, TradingTimelineItemRead } from "./trading";

export type DashboardTone = "neutral" | "ok" | "degraded" | "failed";
export type DashboardWorkflowStatus = "completed" | "action" | "waiting" | "blocked";
export type DashboardWorkflowActionType = "link" | "portfolio-setup";
export type DashboardWorkflowIconKey =
  | "data"
  | "ledger"
  | "research"
  | "risk"
  | "execution"
  | "review";

export type DashboardDatasetRead = {
  code: string;
  name: string;
  status: string;
  status_reason: string;
  latest_data_at: string | null;
  open_quality_issue_count: number;
};

export type DashboardDataSummaryRead = {
  data_item_count: number;
  configured_item_count: number;
  ready_dataset_count: number;
  degraded_dataset_count: number;
  failed_dataset_count: number;
  open_quality_issue_count: number;
  running_job_count: number;
  action_href: string;
  datasets: DashboardDatasetRead[];
};

export type DashboardResearchSummaryRead = {
  market_count: number;
  instrument_count: number;
  watchlist_item_count: number;
  quant_job_count: number;
  completed_quant_job_count: number;
  running_quant_job_count: number;
  quant_action_href: string;
};

export type DashboardSettingsSummaryRead = {
  broker_connection_count: number;
  emergency_stop_active: boolean;
  live_trading_enabled: boolean;
  system_issue_count: number;
};

export type DashboardReviewSummaryRead = {
  portfolio_id: string;
  total_return_rate: string;
  open_action_item_count: number;
  daily_review_count: number;
  trade_count: number;
  trade_review_count: number;
};

export type DashboardTradingSummaryRead = {
  summary: TradingOverviewSummaryRead;
  portfolio_summary: PortfolioSummaryRead | null;
  positions: PositionRead[];
  risk_summary: Record<string, number>;
  timeline: TradingTimelineItemRead[];
};

export type DashboardActionRead = {
  title: string;
  description: string;
  href: string;
  tone: DashboardTone;
  label: string;
  action_label: string;
};

export type DashboardVerdictRead = {
  tone: DashboardTone;
  label: string;
  description: string;
};

export type DashboardWorkflowStepRead = {
  key: string;
  title: string;
  description: string;
  evidence: string;
  href: string;
  icon_key: DashboardWorkflowIconKey;
  status: DashboardWorkflowStatus;
  status_label: string;
  action_label: string | null;
  action_type: DashboardWorkflowActionType;
  is_current: boolean;
};

export type DashboardWorkflowRead = {
  completed_count: number;
  total_count: number;
  current_step: DashboardWorkflowStepRead | null;
  steps: DashboardWorkflowStepRead[];
};

export type DashboardProjectionRead = {
  as_of: string;
  trading: DashboardTradingSummaryRead;
  data: DashboardDataSummaryRead;
  research: DashboardResearchSummaryRead;
  settings: DashboardSettingsSummaryRead;
  review: DashboardReviewSummaryRead | null;
  verdict: DashboardVerdictRead;
  priority_items: DashboardActionRead[];
  workflow: DashboardWorkflowRead;
  findings: string[];
};
