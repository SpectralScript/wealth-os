export type WatchlistCreate = {
  name: string;
  description: string | null;
};

export type WatchlistItemCreate = {
  market: string;
  symbol: string;
  note: string | null;
  priority: number;
  target_price: string | null;
  stop_loss_price: string | null;
};

export type WatchlistItemUpdate = {
  note: string | null;
  priority: number;
  target_price: string | null;
  stop_loss_price: string | null;
};

export type WatchlistItemRead = {
  id: string;
  market: string;
  symbol: string;
  note: string | null;
  priority: number;
  target_price: string | null;
  stop_loss_price: string | null;
  created_at: string;
  updated_at: string;
};

export type WatchlistRead = {
  id: string;
  name: string;
  description: string | null;
  items: WatchlistItemRead[];
  created_at: string;
  updated_at: string;
};
