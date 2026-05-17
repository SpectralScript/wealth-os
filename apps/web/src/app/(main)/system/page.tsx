"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { SystemStatus } from "@/features/system/system-status";

export default function SystemPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <SystemStatus accessToken={accessToken} />
    </MainShell>
  );
}
