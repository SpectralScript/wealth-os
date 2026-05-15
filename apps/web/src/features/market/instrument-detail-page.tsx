"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";

import { InstrumentDetail } from "./instrument-detail";

type InstrumentDetailPageProps = {
  marketCode: string;
  symbol: string;
};

export function InstrumentDetailPage({ marketCode, symbol }: InstrumentDetailPageProps) {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <InstrumentDetail accessToken={accessToken} marketCode={marketCode} symbol={symbol} />
    </MainShell>
  );
}
