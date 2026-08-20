import type { InstrumentListResponse, MarketRead } from "./market";
import type { NewsArticleRead } from "./news";
import type { WatchlistRead } from "./watchlist";

export type ResearchOverviewRead = {
  projection_version?: "v2";
  cache_key?: string;
  as_of: string;
  markets: MarketRead[];
  instruments: InstrumentListResponse;
  watchlists: WatchlistRead[];
  news_articles: NewsArticleRead[];
  findings: string[];
};

export type ResearchEvidenceRecordRead = {
  record_id: string;
  data_item_code: string;
  provider_code: string;
  subject: string;
  period: string;
  values: Record<string, unknown>;
  value_field_count: number;
  values_truncated: boolean;
  effective_at: string;
  known_at: string;
  ingested_at: string;
  source_hash: string;
  revision_count: number;
};

export type ResearchDataContextRead = {
  as_of: string;
  symbol: string | null;
  macro_records: ResearchEvidenceRecordRead[];
  money_flow_records: ResearchEvidenceRecordRead[];
  open_quality_issue_count: number;
  findings: string[];
};
