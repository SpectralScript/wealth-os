import type { DataJobRead } from "./datahub";

export type DataProviderRead = {
  id: string;
  code: string;
  name: string;
  provider_type: string;
  is_active: boolean;
};

export type IngestionJobRead = {
  id: string;
  job_type: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  source_path: string | null;
  message: string | null;
  provider: DataProviderRead;
};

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

export type FxRateCreate = {
  provider_code: string;
  base_currency: string;
  quote_currency: string;
  rate_date: string;
  rate: string;
  known_at: string;
  source_reference: string;
};

export type FxRateRead = {
  id: string;
  provider_id: string;
  base_currency: string;
  quote_currency: string;
  rate_date: string;
  rate: string;
  source_reference: string | null;
  source_hash: string;
  known_at: string;
  ingested_at: string;
  created_at: string;
  provider: DataProviderRead;
};

export type FxRateSyncRequest = {
  start: string;
  end: string;
  pairs: string[];
};

export type FxRateSyncRead = {
  job: DataJobRead;
  records_fetched: number;
  records_inserted: number;
  records_reused: number;
  quality_issue_count: number;
};

export type DataQualityResultRead = {
  id: string;
  market: string | null;
  symbol: string | null;
  trade_date: string | null;
  check_code: string;
  severity: string;
  message: string;
  details: Record<string, unknown>;
  job: IngestionJobRead;
};
