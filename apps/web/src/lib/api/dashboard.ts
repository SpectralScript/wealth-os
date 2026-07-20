import type { DashboardProjectionRead } from "@/types/dashboard";

import { getJson } from "./core";

export function fetchDashboardOverview(
  accessToken: string,
): Promise<DashboardProjectionRead> {
  return getJson<DashboardProjectionRead>("/api/v1/dashboard/overview", accessToken);
}
