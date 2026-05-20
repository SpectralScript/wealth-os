"use client";

import { useSession } from "@/features/auth/session-context";

import { InstrumentDetail } from "./instrument-detail";

type InstrumentDetailPageProps = {
  marketCode: string;
  symbol: string;
};

export function InstrumentDetailPage({ marketCode, symbol }: InstrumentDetailPageProps) {
  const { accessToken } = useSession();

  return <InstrumentDetail accessToken={accessToken} marketCode={marketCode} symbol={symbol} />;
}
