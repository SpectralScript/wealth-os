import type {
  TradeRead,
} from "@/types/order";
import type { TradingOverviewFilters, TradingOverviewRead } from "@/types/trading";

import { getJson } from "./core";

export function fetchTrades(
  accessToken: string | null | undefined,
  filters?: { id?: string; limit?: number; offset?: number },
): Promise<TradeRead[]> {
  const params = new URLSearchParams();
  if (filters?.id) {
    params.set("id", filters.id);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<TradeRead[]>(`/api/v1/orders/trades${query ? `?${query}` : ""}`, accessToken);
}

export function fetchTradingOverview(
  accessToken: string | null | undefined,
  filters: TradingOverviewFilters = {},
): Promise<TradingOverviewRead> {
  const params = new URLSearchParams();
  if (filters.portfolioId) {
    params.set("portfolio_id", filters.portfolioId);
  }
  if (filters.accountId) {
    params.set("account_id", filters.accountId);
  }
  if (filters.tradeDate) {
    params.set("trade_date", filters.tradeDate);
  }
  if (filters.brokerType) {
    params.set("broker_type", filters.brokerType);
  }
  if (filters.environment) {
    params.set("environment", filters.environment);
  }
  if (filters.workspace) {
    params.set("workspace", filters.workspace);
  }
  const query = params.toString();
  return getJson<TradingOverviewRead>(
    `/api/v1/trading/overview${query ? `?${query}` : ""}`,
    accessToken,
  );
}
