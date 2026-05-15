"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { InstrumentList } from "@/features/market/instrument-list";

export default function InstrumentsPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <InstrumentList accessToken={accessToken} />
    </MainShell>
  );
}
