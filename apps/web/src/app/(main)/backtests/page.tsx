"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { BacktestCenter } from "@/features/backtest/backtest-center";

export default function BacktestsPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <BacktestCenter accessToken={accessToken} />
    </MainShell>
  );
}
