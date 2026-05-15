"use client";

import { MainShell } from "@/components/layout/main-shell";
import { useSession } from "@/features/auth/session-context";
import { NewsRadar } from "@/features/news/news-radar";

export default function NewsPage() {
  const { accessToken } = useSession();

  return (
    <MainShell>
      <NewsRadar accessToken={accessToken} />
    </MainShell>
  );
}
