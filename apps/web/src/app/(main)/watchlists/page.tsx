"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { WatchlistOverview } from "@/features/watchlist/watchlist-overview";

export default function WatchlistsPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <WatchlistOverview accessToken={accessToken} />
    </MainShell>
  );
}
