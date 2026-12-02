import { marketWatchlistPage } from "@/components/layout/main-navigation";
import { MarketFavoritesWorkspace } from "@/features/market/market-favorites-workspace";

export const metadata = { title: marketWatchlistPage.label };

export default function MarketWatchlistPage() {
  return <MarketFavoritesWorkspace />;
}
