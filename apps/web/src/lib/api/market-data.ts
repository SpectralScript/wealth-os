import type {
  FxRateCreate,
  FxRateRead,
  FxRateSyncRead,
  FxRateSyncRequest,
} from "@/types/market-data";

import { getJson, postJson } from "./core";

export function fetchFxRates(
  accessToken: string,
  filters?: {
    baseCurrency?: string;
    quoteCurrency?: string;
    limit?: number;
  },
): Promise<FxRateRead[]> {
  const params = new URLSearchParams();
  if (filters?.baseCurrency) {
    params.set("base_currency", filters.baseCurrency);
  }
  if (filters?.quoteCurrency) {
    params.set("quote_currency", filters.quoteCurrency);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<FxRateRead[]>(
    `/api/v1/market-data/fx-rates${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function createFxRate(
  accessToken: string,
  payload: FxRateCreate,
): Promise<FxRateRead> {
  return postJson<FxRateRead, FxRateCreate>(
    "/api/v1/market-data/fx-rates",
    payload,
    accessToken,
  );
}

export function syncFxRates(
  accessToken: string,
  payload: FxRateSyncRequest,
): Promise<FxRateSyncRead> {
  return postJson<FxRateSyncRead, FxRateSyncRequest>(
    "/api/v1/market-data/fx-rates/sync",
    payload,
    accessToken,
  );
}
