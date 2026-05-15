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
