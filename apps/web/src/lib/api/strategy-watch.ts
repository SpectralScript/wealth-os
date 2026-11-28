import type { OpenApiSchemas } from "@/types/openapi.generated";

import { ApiClientError, authHeaders, getApiBaseUrl, getJson, postJson } from "./core";

export type StrategyWatchCode = OpenApiSchemas["StrategyWatchRead"]["strategy"];
export type StrategyWatch = OpenApiSchemas["StrategyWatchRead"];
export type StrategyWatchTarget = OpenApiSchemas["StrategyWatchTargetRead"];

export const strategyWatchKey = (owner: string, strategy: StrategyWatchCode) => ["strategy-watch", owner, strategy];

export const readStrategyWatch = (token: string, strategy: StrategyWatchCode, signal?: AbortSignal) =>
  getJson<StrategyWatch>(`/api/v1/watchlists/strategies/${strategy}`, token, signal);

export const addStrategyWatch = (token: string, strategy: StrategyWatchCode, id: string) =>
  postJson<StrategyWatch, OpenApiSchemas["StrategyWatchAdd"]>(
    `/api/v1/watchlists/strategies/${strategy}/items`, { instrument_id: id }, token,
  );

export async function removeStrategyWatch(token: string, strategy: StrategyWatchCode, id: string) {
  const response = await fetch(
    `${getApiBaseUrl()}/api/v1/watchlists/strategies/${strategy}/items/${encodeURIComponent(id)}`,
    { method: "DELETE", headers: authHeaders(token) },
  );
  if (!response.ok) throw await ApiClientError.fromResponse(response);
  return response.json() as Promise<StrategyWatch>;
}
