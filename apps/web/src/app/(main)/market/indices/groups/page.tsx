import { marketIndexSections } from "@/components/layout/main-navigation";
import { MarketAnalysisWorkspace } from "@/features/market/market-analysis-workspace";

export const metadata = { title: marketIndexSections.groups.label };

export default function MarketGroupsPage() {
  return <MarketAnalysisWorkspace mode="indices" indexSection="groups" />;
}
