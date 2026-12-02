import { marketWorkspaces } from "@/components/layout/main-navigation";
import { MarketAnomaliesWorkspace } from "@/features/market/market-anomalies-workspace";

export const metadata = { title: marketWorkspaces.anomalies.label };

export default function MarketAnomaliesPage() {
  return <MarketAnomaliesWorkspace />;
}
