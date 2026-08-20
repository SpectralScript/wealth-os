import type { NewsArticleRead } from "@/types/news";
import type {
  ResearchDataContextRead,
  ResearchOverviewRead,
} from "@/types/research";

import { getJson } from "./core";

export function fetchResearchOverview(
  accessToken: string,
): Promise<ResearchOverviewRead> {
  return getJson<ResearchOverviewRead>("/api/v1/research/overview", accessToken);
}

export function fetchResearchDataContext(
  accessToken: string,
  params: {
    symbol?: string | null;
    asOf?: string | null;
  } = {},
): Promise<ResearchDataContextRead> {
  const searchParams = new URLSearchParams();
  if (params.symbol) {
    searchParams.set("symbol", params.symbol);
  }
  if (params.asOf) {
    searchParams.set("as_of", params.asOf);
  }
  const query = searchParams.size > 0 ? `?${searchParams.toString()}` : "";
  return getJson<ResearchDataContextRead>(
    `/api/v1/research/data-context${query}`,
    accessToken,
  );
}

export function fetchNewsArticles(
  accessToken: string | null | undefined,
  filters?: {
    market?: string;
    symbol?: string;
    eventType?: string;
    importanceMin?: number;
    limit?: number;
    offset?: number;
    q?: string;
  },
): Promise<NewsArticleRead[]> {
  const params = new URLSearchParams();
  if (filters?.market) params.set("market", filters.market);
  if (filters?.symbol) params.set("symbol", filters.symbol);
  if (filters?.eventType) params.set("event_type", filters.eventType);
  if (filters?.importanceMin !== undefined) {
    params.set("importance_min", String(filters.importanceMin));
  }
  if (filters?.limit) params.set("limit", String(filters.limit));
  if (filters?.offset) params.set("offset", String(filters.offset));
  if (filters?.q) params.set("q", filters.q);
  const query = params.toString();
  return getJson<NewsArticleRead[]>(
    `/api/v1/news/articles${query ? `?${query}` : ""}`,
    accessToken,
  );
}
