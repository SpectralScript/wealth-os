import { marketWorkspaces } from "@/components/layout/main-navigation";
import { MarketAnalysisWorkspace } from "@/features/market/market-analysis-workspace";

export const metadata = { title: marketWorkspaces.instruments.label };

export default async function MarketInstrumentsPage({ searchParams }: {
  searchParams: Promise<{ symbol?: string | string[]; kind?: string | string[] }>;
}) {
  const { symbol, kind } = await searchParams;
  const initialSymbol = typeof symbol === "string" ? symbol : undefined;
  const initialKind = kind === "fund" ? "fund" : "stock";
  return <MarketAnalysisWorkspace key={`${initialKind}:${initialSymbol ?? ""}`}
    mode="instruments" initialSymbol={initialSymbol} initialKind={initialKind} />;
}
