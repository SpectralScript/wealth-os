import { marketIndexSections } from "@/components/layout/main-navigation";
import { MarketAnalysisWorkspace } from "@/features/market/market-analysis-workspace";

export const metadata = { title: marketIndexSections.industries.label };

export default function MarketIndustriesPage() {
  return <MarketAnalysisWorkspace mode="indices" indexSection="industries" />;
}
