import { marketIndexSections } from "@/components/layout/main-navigation";
import { StockClusteringWorkspace } from "@/features/market/stock-clustering-workspace";

export const metadata = { title: marketIndexSections.clusters.label };

export default function MarketClustersPage() {
  return <StockClusteringWorkspace />;
}
