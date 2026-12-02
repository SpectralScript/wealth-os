import { marketWorkspaces } from "@/components/layout/main-navigation";
import { MarketAnalysisWorkspace } from "@/features/market/market-analysis-workspace";

export const metadata = { title: marketWorkspaces.instruments.label };

export default async function MarketInstrumentsPage({ searchParams }: {
  searchParams: Promise<{ symbol?: string | string[]; kind?: string | string[]; q?: string | string[] }>;
}) {
  const { symbol, kind, q } = await searchParams;
  const initialSymbol = typeof symbol === "string" ? symbol : undefined;
  const initialQuery = typeof q === "string" ? q.trim().slice(0, 64) : undefined;
  const initialKind = kind === "fund" ? "fund" : "stock";
  return <MarketAnalysisWorkspace key={JSON.stringify([initialKind, initialSymbol, initialQuery])}
    mode="instruments" initialSymbol={initialSymbol} initialKind={initialKind} initialQuery={initialQuery} />;
}
