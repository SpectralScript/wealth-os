import { redirect } from "next/navigation";

import { marketWorkspaces } from "@/components/layout/main-navigation";

export default async function LegacyInstrumentDirectoryPage({ searchParams }: {
  searchParams: Promise<{ q?: string | string[]; kind?: string | string[] }>;
}) {
  const { q, kind } = await searchParams;
  const query = new URLSearchParams();
  if (kind === "fund" || kind === "etf") query.set("kind", "fund");
  if (typeof q === "string" && q.trim()) query.set("q", q.trim().slice(0, 64));
  redirect(`${marketWorkspaces.instruments.href}${query.size ? `?${query}` : ""}`);
}
