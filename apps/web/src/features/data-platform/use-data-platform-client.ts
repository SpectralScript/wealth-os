"use client";

import { useMemo } from "react";

import { useSession } from "@/features/auth/session-context";
import { createDataPlatformClient } from "@/lib/api/data-platform";

export function useDataPlatformClient() {
  const { accessToken, status } = useSession();
  const client = useMemo(
    () => (accessToken ? createDataPlatformClient(accessToken) : null),
    [accessToken],
  );
  return { client, isAuthenticated: status === "authenticated" };
}
