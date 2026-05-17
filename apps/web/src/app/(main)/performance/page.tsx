"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { ReviewCenter } from "@/features/review/review-center";

export default function PerformancePage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <ReviewCenter accessToken={accessToken} />
    </MainShell>
  );
}
