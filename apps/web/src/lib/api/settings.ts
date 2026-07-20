import type { SettingsOverviewRead } from "@/types/settings";

import { getJson } from "./core";

export function fetchSettingsOverview(accessToken: string): Promise<SettingsOverviewRead> {
  return getJson<SettingsOverviewRead>("/api/v1/settings/overview", accessToken);
}
