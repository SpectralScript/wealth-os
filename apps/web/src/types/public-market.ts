export type PublicMarketItem = {
  symbol: string;
  name: string;
  market: string;
  price: number | null;
  change: number | null;
  change_percent: number | null;
  updated_at: string | null;
  points: number[];
};

export type PublicMarketOverview = {
  source: string;
  updated_at: string;
  items: PublicMarketItem[];
};
