"use client";

import { useMemo } from "react";

import { useSession } from "@/features/auth/session-context";
import { createDataPlatformClient, type DataPlatformClient } from "@/lib/api/data-platform";

export function useDataPlatformClient(): { client: DataPlatformClient | null; isAuthenticated: boolean; cacheScope?: string } {
  const { accessToken, status, user } = useSession();
  const client = useMemo(
    () => (accessToken ? createDataPlatformClient(accessToken) : null),
    [accessToken],
  );
  return { client, isAuthenticated: status === "authenticated", cacheScope: user ? `${user.id}:${[...user.roles].sort().join(",")}` : "anonymous" };
}
