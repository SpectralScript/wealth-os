"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { DataCenter } from "@/features/data/data-center";

export default function DataPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <DataCenter accessToken={accessToken} />
    </MainShell>
  );
}
