import { marketIndexSections } from "@/components/layout/main-navigation";
import { MarketAnalysisWorkspace } from "@/features/market/market-analysis-workspace";

export const metadata = { title: marketIndexSections.themes.label };

export default function MarketThemesPage() {
  return <MarketAnalysisWorkspace mode="indices" indexSection="themes" />;
}
