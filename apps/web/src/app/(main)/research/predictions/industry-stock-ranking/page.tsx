import { StockRankingWorkspace } from "@/features/prediction-research/stock-ranking-workspace";

export const metadata = { title: "行业内选股" };

export default function IndustryStockRankingPage() {
  return <StockRankingWorkspace industry />;
}
