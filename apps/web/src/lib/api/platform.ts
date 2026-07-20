import type { HealthResponse } from "@/types/health";
import type { PublicMarketOverview } from "@/types/public-market";

import { getApiBaseUrl } from "./core";

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch(`${getApiBaseUrl()}/health`, {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`健康检查失败，状态码 ${response.status}`);
  }

  return response.json() as Promise<HealthResponse>;
}

export async function fetchPublicMarketOverview(): Promise<PublicMarketOverview> {
  const response = await fetch("/api/public-market", {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`公开行情加载失败，状态码 ${response.status}`);
  }

  return response.json() as Promise<PublicMarketOverview>;
}
