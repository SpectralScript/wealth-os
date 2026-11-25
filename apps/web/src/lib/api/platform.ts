import type { HealthResponse } from "@/types/health";
import type { PublicMarketOverview } from "@/types/public-market";

import { ApiClientError, getApiBaseUrl } from "./core";

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${getApiBaseUrl()}/health`, {
    cache: "no-store",
    signal,
  });

  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
  }

  return response.json() as Promise<HealthResponse>;
}

export async function fetchPublicMarketOverview(): Promise<PublicMarketOverview> {
  const response = await fetch("/api/public-market", {
    cache: "no-store",
  });

  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
  }

  return response.json() as Promise<PublicMarketOverview>;
}
