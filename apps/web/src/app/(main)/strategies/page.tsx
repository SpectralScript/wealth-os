"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { StrategyCenter } from "@/features/strategy/strategy-center";

export default function StrategiesPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <StrategyCenter accessToken={accessToken} />
    </MainShell>
  );
}
