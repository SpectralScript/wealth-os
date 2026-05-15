"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { MarketOverview } from "@/features/market/market-overview";

export default function MarketsPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <MarketOverview accessToken={accessToken} />
    </MainShell>
  );
}
