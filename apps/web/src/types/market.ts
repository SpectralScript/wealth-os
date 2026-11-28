import type { OpenApiSchemas } from "@/types/openapi.generated";

export type DailyBarRead = {
  id: string;
  instrument_id?: string | null;
  market: string;
  symbol: string;
  trade_date: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: number;
  amount: string;
};

export type ExchangeRead = {
  id: string;
  code: string;
  name: string;
};

export type MarketReferenceRead = {
  id: string;
  code: string;
  name: string;
  country_code: string | null;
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
  research_object?: OpenApiSchemas["FinancialObjectRead"];
  listing_board?: OpenApiSchemas["StockListingBoard"] | null;
  lot_size: number;
  tick_size: string;
  listing_status: string;
  listed_on: string | null;
  delisted_on: string | null;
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
  identifiers: InstrumentIdentifierRead[];
  corporate_actions: CorporateActionRead[];
};

export type InstrumentIdentifierRead = {
  id: string;
  instrument_id: string;
  identifier_type: string;
  value: string;
  provider_code: string;
  valid_from: string;
  valid_to: string | null;
  known_at: string;
  ingested_at: string;
  is_primary: boolean;
  metadata: Record<string, unknown>;
};

export type CorporateActionRead = {
  id: string;
  instrument_id: string;
  action_type: string;
  provider_code: string;
  source_event_id: string;
  source_hash: string;
  ex_date: string;
  record_date: string | null;
  payable_date: string | null;
  effective_at: string;
  known_at: string;
  ingested_at: string;
  status: string;
  terms: Record<string, unknown>;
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
