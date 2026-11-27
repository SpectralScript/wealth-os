import { marketWorkspaces } from "@/components/layout/main-navigation";
import { MarketEnvironment } from "@/features/market/market-environment";

export const metadata = { title: marketWorkspaces.overview.label };

export default function MarketOverviewPage() {
  return <MarketEnvironment />;
}
