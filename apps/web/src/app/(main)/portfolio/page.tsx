"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { PortfolioOverview } from "@/features/portfolio/portfolio-overview";

export default function PortfolioPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <PortfolioOverview accessToken={accessToken} />
    </MainShell>
  );
}
