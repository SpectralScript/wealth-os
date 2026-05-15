"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { MarketDataOverview } from "@/features/market-data/market-data-overview";

export default function MarketDataPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <MarketDataOverview accessToken={accessToken} />
    </MainShell>
  );
}
