import type {
  InstrumentListResponse,
  InstrumentProfileRead,
  InstrumentRead,
  MarketCalendarRead,
  MarketRead,
  MarketRuleRead,
  MarketSessionRead,
} from "@/types/market";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson } from "./core";

export function fetchMarkets(accessToken?: string | null): Promise<MarketRead[]> {
  return getJson<MarketRead[]>("/api/v1/markets", accessToken);
}

export function fetchMarketCalendar(
  accessToken: string | null | undefined,
  marketCode: string,
  range?: { start?: string; end?: string; month?: string },
): Promise<MarketCalendarRead[]> {
  const params = new URLSearchParams();
  if (range?.month) {
    params.set("month", range.month);
  }
  if (range?.start) {
    params.set("start", range.start);
  }
  if (range?.end) {
    params.set("end", range.end);
  }
  const query = params.toString();
  return getJson<MarketCalendarRead[]>(
    `/api/v1/markets/${marketCode}/calendar${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchMarketRules(
  accessToken: string | null | undefined,
  marketCode: string,
  filters?: string | { tradeDate?: string; ruleCode?: string; exchange?: string },
): Promise<MarketRuleRead[]> {
  const normalizedFilters = typeof filters === "string" ? { tradeDate: filters } : filters;
  const params = new URLSearchParams();
  if (normalizedFilters?.tradeDate) {
    params.set("trade_date", normalizedFilters.tradeDate);
  }
  if (normalizedFilters?.ruleCode) {
    params.set("rule_code", normalizedFilters.ruleCode);
  }
  if (normalizedFilters?.exchange) {
    params.set("exchange", normalizedFilters.exchange);
  }
  const query = params.toString();
  return getJson<MarketRuleRead[]>(
    `/api/v1/markets/${marketCode}/rules${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchMarketSessions(
  accessToken: string | null | undefined,
  marketCode: string,
): Promise<MarketSessionRead[]> {
  return getJson<MarketSessionRead[]>(`/api/v1/markets/${marketCode}/sessions`, accessToken);
}

export function fetchInstruments(
  accessToken?: string | null,
  filters?: {
    market?: string;
    q?: string;
    kind?: OpenApiSchemas["FinancialObjectRead"]["kind"];
    role?: OpenApiSchemas["FinancialObjectRead"]["role"];
    limit?: number;
    offset?: number;
    sort?: "market" | "-market" | "symbol" | "-symbol" | "name" | "-name";
  },
  signal?: AbortSignal,
): Promise<InstrumentListResponse> {
  const params = new URLSearchParams();
  if (filters?.market) {
    params.set("market", filters.market);
  }
  if (filters?.q) {
    params.set("q", filters.q);
  }
  if (filters?.kind) params.set("kind", filters.kind);
  if (filters?.role) params.set("role", filters.role);
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  if (filters?.sort) {
    params.set("sort", filters.sort);
  }
  const query = params.toString();
  return getJson<InstrumentListResponse>(
    `/api/v1/instruments${query ? `?${query}` : ""}`,
    accessToken,
    signal,
  );
}

export function fetchInstrumentResearchIdentity(
  token: string, id: string, asOf: string, signal?: AbortSignal,
) {
  const query = new URLSearchParams({ as_of: asOf });
  return getJson<OpenApiSchemas["InstrumentResearchIdentity"]>(
    `/api/v1/financial-objects/instruments/${encodeURIComponent(id)}?${query}`, token, signal,
  );
}

export function fetchInstrument(
  accessToken: string | null | undefined,
  marketCode: string,
  symbol: string,
): Promise<InstrumentRead> {
  return getJson<InstrumentRead>(
    `/api/v1/instruments/${encodeURIComponent(marketCode)}/${encodeURIComponent(symbol)}`,
    accessToken,
  );
}

export function fetchInstrumentProfile(
  accessToken: string | null | undefined,
  marketCode: string,
  symbol: string,
): Promise<InstrumentProfileRead> {
  return getJson<InstrumentProfileRead>(
    `/api/v1/instruments/${encodeURIComponent(marketCode)}/${encodeURIComponent(symbol)}/profile`,
    accessToken,
  );
}

export function fetchRegisteredStockNames(token: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["RegisteredStockNameRead"][]>(
    "/api/v1/market-monitor/instruments/stock-names?include_securities=true", token, signal,
  );
}

export function fetchSecurityNames(token: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["SecurityNameDirectoryRead"]>(
    "/api/v1/market-monitor/instruments/security-names", token, signal,
  );
}
