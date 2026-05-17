"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { BrokerStatus } from "@/features/brokers/broker-status";

export default function BrokersPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <BrokerStatus accessToken={accessToken} />
    </MainShell>
  );
}
