import type { BrokerReceipt, Run } from "./model";

type Point = [string, number];
export type Trade = Pick<
  Run["fills"][number],
  "day" | "symbol" | "name" | "price" | "fee" | "profit" | "qty" | "side" | "funding"
> & BrokerReceipt & {
  status: string;
  signal?: string;
  planned?: number;
  guard?: number | null;
  budget?: number;
  reason?: string;
  close?: number | null;
  financing_amount?: string | null;
};
type Plan = Pick<Trade, "symbol" | "name" | "qty" | "side" | "funding" | "reason">;
export type ReplayDay = {
  day: string;
  equity: number;
  cash: number;
  debt: number;
  signals: Plan[];
  positions?: (Pick<Run["positions"][number], "symbol" | "qty" | "close"> & { name?: string })[];
  stocks?: number;
  funds?: number;
  due?: number;
  count?: number;
  weight?: number;
  deferred?: number;
  interest?: number;
  reason?: string;
};
export type ReplayPosition = {
  symbol: string;
  name?: string;
  qty: number;
  close: number | null;
  cost?: number;
  module?: string;
  bought?: string;
  signal_cost?: number;
};
export type Ledger = {
  annual?: number | null;
  source?: string;
  strategy: string;
  version: string;
  capital: number;
  days: ReplayDay[];
  fills: Trade[];
  positions?: ReplayPosition[];
  interest?: number;
  costs?: number;
  rounds?: number;
  original?: Point[];
  benchmark?: Point[];
  note: string;
};
export function attachPlans(days: ReplayDay[], fills: Trade[]) {
  const byDate = new Map(days.map((d) => [d.day, d]));
  for (const f of fills) {
    if (!f.signal || f.planned == null) continue;
    byDate.get(f.signal)?.signals.push({ ...f, qty: f.planned });
  }
}
