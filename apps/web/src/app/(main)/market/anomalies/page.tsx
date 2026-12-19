import { marketWorkspaces } from "@/components/layout/main-navigation";
import { MarketAnomaliesWorkspace } from "@/features/market/market-anomalies-workspace";

export const metadata = { title: marketWorkspaces.anomalies.label };

export default async function MarketAnomaliesPage({ searchParams }: { searchParams: Promise<{ signal?: string; day?: string; batch?: string; symbol?: string }> }) {
  const {signal,day,batch,symbol} = await searchParams;
  const initial = {signal,day,batch,symbol};
  return <MarketAnomaliesWorkspace key={JSON.stringify(initial)} initial={initial} />;
}
