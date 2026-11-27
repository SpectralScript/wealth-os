import { marketWorkspaces } from "@/components/layout/main-navigation";
import { MarketAnalysisWorkspace } from "@/features/market/market-analysis-workspace";

export const metadata = { title: marketWorkspaces.indices.label };

export default async function MarketIndicesPage({ searchParams }: {
  searchParams: Promise<{ symbol?: string | string[] }>;
}) {
  const { symbol } = await searchParams;
  return <MarketAnalysisWorkspace mode="indices" initialSymbol={typeof symbol === "string" ? symbol : undefined} />;
}
