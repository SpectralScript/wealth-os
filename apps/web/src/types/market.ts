import type { DailyBarRead } from "./market-data";

export type ExchangeRead = {
  id: string;
  code: string;
  name: string;
};

export type MarketReferenceRead = {
  id: string;
  code: string;
  name: string;
  currency: string;
  timezone: string;
};

export type MarketRead = MarketReferenceRead & {
  exchanges: ExchangeRead[];
};

export type InstrumentRead = {
  id: string;
  symbol: string;
  name: string;
  instrument_type: string;
  lot_size: number;
  tick_size: string;
  listing_status: string;
  market: MarketReferenceRead;
  exchange: ExchangeRead;
};

export type InstrumentListResponse = {
  items: InstrumentRead[];
  total: number;
  limit: number;
  offset: number;
  has_next: boolean;
};

export type InstrumentDataFreshnessRead = {
  latest_trade_date: string | null;
  latest_provider_code: string | null;
  expected_latest_trade_date: string | null;
  status: "fresh" | "stale" | "missing" | "unknown" | string;
  open_quality_issue_count: number;
  worst_quality_severity: string | null;
  quality_issue_types: string[];
};

export type InstrumentProfileRead = {
  instrument: InstrumentRead;
  daily_bars: DailyBarRead[];
  data_freshness: InstrumentDataFreshnessRead;
};

export type MarketCalendarRead = {
  id: string;
  trade_date: string;
  is_open: boolean;
  note: string | null;
};

export type MarketSessionRead = {
  id: string;
  name: string;
  start_time: string;
  end_time: string;
  order: number;
};

export type MarketRuleRead = {
  id: string;
  rule_code: string;
  effective_from: string;
  effective_to: string | null;
  rules: Record<string, unknown>;
  exchange: ExchangeRead | null;
};
