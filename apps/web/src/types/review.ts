export type DailyReviewCreate = {
  portfolio_id: string;
  review_date: string;
  market_summary?: string | null;
  discipline_score?: number | null;
  mood_score?: number | null;
  key_decisions?: string[] | null;
  action_items?: string[] | null;
};

export type DailyReviewRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  review_date: string;
  market_summary: string | null;
  discipline_score: number | null;
  mood_score: number | null;
  key_decisions: string[];
  action_items: string[];
  created_at: string;
  updated_at: string;
};

export type TradeReviewCreate = {
  trade_id: string;
  review_date: string;
  thesis?: string | null;
  execution_notes?: string | null;
  outcome: string;
  lessons?: string[] | null;
};

export type TradeReviewRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  trade_id: string;
  review_date: string;
  thesis: string | null;
  execution_notes: string | null;
  outcome: string;
  lessons: string[];
  created_at: string;
  updated_at: string;
};

export type MistakeReviewCreate = {
  portfolio_id: string;
  trade_review_id?: string | null;
  mistake_type: string;
  severity: string;
  description: string;
  root_cause?: string | null;
  prevention?: string | null;
  occurred_on: string;
};

export type PerformanceDailyRead = {
  id: string;
  portfolio_id: string;
  performance_date: string;
  attribution_type: string;
  beginning_equity: string;
  ending_equity: string;
  cash_flow: string;
  realized_pnl: string;
  unrealized_pnl: string;
  fee: string;
  return_rate: string;
  attribution: Record<string, unknown>;
  created_at: string;
};

export type MistakeReviewRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  trade_review_id: string | null;
  mistake_type: string;
  severity: string;
  description: string;
  root_cause: string | null;
  prevention: string | null;
  occurred_on: string;
  created_at: string;
  updated_at: string;
};

export type ReviewOverviewRead = {
  portfolio_id: string;
  start: string;
  end: string;
  daily_review_count: number;
  trade_count: number;
  trade_review_count: number;
  mistake_count: number;
  open_action_item_count: number;
  latest_performance_date: string | null;
  latest_return_rate: string;
  total_return_rate: string;
  total_realized_pnl: string;
  total_unrealized_pnl: string;
  total_fee: string;
  net_pnl: string;
};

export type MonthlyReviewGenerate = {
  portfolio_id: string;
  year: number;
  month: number;
};

export type MonthlyReviewRead = {
  id: string;
  user_id: string;
  portfolio_id: string;
  year: number;
  month: number;
  summary: string | null;
  performance_summary: Record<string, unknown>;
  attribution_summary: Record<string, unknown>;
  mistake_summary: Record<string, unknown>;
  action_items: string[];
  created_at: string;
  updated_at: string;
};
