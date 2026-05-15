"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { RiskCenter } from "@/features/risk/risk-center";

export default function RiskPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <RiskCenter accessToken={accessToken} />
    </MainShell>
  );
}
