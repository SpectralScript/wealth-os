import { marketWorkspaces } from "@/components/layout/main-navigation";
import { MarketAnalysisWorkspace } from "@/features/market/market-analysis-workspace";

export const metadata = { title: marketWorkspaces.instruments.label };

export default function MarketInstrumentsPage() {
  return <MarketAnalysisWorkspace mode="instruments" />;
}
