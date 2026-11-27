"use client";

import { useRouter } from "next/navigation";

import { useSession } from "@/features/auth/session-context";

import { InstrumentDetail } from "./instrument-detail";

type InstrumentDetailPageProps = {
  marketCode: string;
  symbol: string;
};

export function InstrumentDetailPage({ marketCode, symbol }: InstrumentDetailPageProps) {
  const router = useRouter();
  const { accessToken, user } = useSession();

  return (
    <InstrumentDetail
      accessToken={accessToken}
      isAdmin={user?.roles.includes("admin") ?? false}
      key={JSON.stringify([marketCode, symbol])}
      marketCode={marketCode}
      onSymbolApplied={(newSymbol) => {
        router.replace(
          `/research/instruments/${encodeURIComponent(marketCode)}/${encodeURIComponent(
            newSymbol,
          )}#instrument-identity`,
        );
      }}
      symbol={symbol}
    />
  );
}
