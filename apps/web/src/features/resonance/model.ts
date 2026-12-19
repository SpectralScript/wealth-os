import { dividendSeries, listedDividends } from "./strategy-label";
export { benchmarkLabel, resonanceSeries } from "./strategy-label";

export type Mode = "history" | "live";
export type Benchmark = {
  code: string;
  name: string;
  stock: number;
  industry: number;
  annual: number;
  drawdown: number;
  sharpe: number;
  stress: number;
};
export type Stock = {
  symbol: string;
  name: string;
  industry: string;
  close: number;
  qty: number;
  market?: string;
  ledger_symbol?: string;
};
export type Holding = Stock & {
  leg?: string;
  term?: number;
  cost: number;
  signal_cost?: number;
  available?: number;
  next_available?: number;
  stale?: boolean;
  age: number;
  bought: string;
};
export type Signal = Stock & {
  reserved?: number;
  funding?: "现金买入" | "融资买入" | "分笔买入";
  parts?: { qty: number; funding: "现金买入" | "融资买入" }[];
  manual?: boolean;
  side: "买入" | "卖出";
  day: string;
  due: string;
  limit: number | null;
  reason: string;
  ratio?: number;
  position?: number;
  weight?: number;
};
type Fill = {
  name?: string | null;
  funding?: string | null;
  day: string;
  symbol: string;
  side: string;
  qty: number;
  price: number | null;
  status: string;
  fee: number;
  profit?: number | null;
};
type Day = {
  signal_due?: string;
  before_replay?: Signal[];
  backfilled?: boolean;
  recalculated?: boolean;
  issued_at?: string;
  auction_day?: string;
  shadow_active?: boolean;
  basis?: { net_flow?: number; balance?: number; cash?: number; debt?: number };
  issued?: Signal[];
  execution?: Signal[];
  strategy?: string;
  account_id?: string;
  rules?: Rules;
  historical?: boolean;
  positions?: Holding[];
  day: string;
  equity: number;
  debt: number;
  cash: number;
  reason: string;
  signals: Signal[];
  replayed: boolean;
  recorded: string;
  source: string;
};
type SignalStatus = {
  kind: "waiting" | "calculating" | "review";
  reason: string;
  action?: "ledger" | "source";
  started_at?: string;
  partial?: boolean;
};

export const signalLabels = { waiting: "等待数据更新", calculating: "自动重算中", review: "待核对" };

export function signalStatus(run: Summary): SignalStatus | undefined {
  if (!run.active || run.paused || run.mode !== "live") return;
  if (run.signal_status) return run.signal_status;
  if (run.error) return { kind: "waiting", reason: run.error };
  if (run.awaiting_close) return {
    kind: "waiting",
    reason: run.awaiting_close.day + " 账本已更新，收盘后按实际持仓生成下一次信号。",
  };
}

// 仅加快读取服务端已核验计划，不触发核验或重新生成委托。
export function livePlanInterval(now = Date.now(), runs: Summary[] = []) {
  const states = runs.map((run) => signalStatus(run)?.kind);
  if (states.includes("calculating")) return 3000;
  const beijing = new Date(now + 8 * 3600_000);
  const weekday = beijing.getUTCDay();
  const minute = beijing.getUTCHours() * 60 + beijing.getUTCMinutes();
  if (weekday >= 1 && weekday <= 5 && minute >= 8 * 60 + 40 && minute < 9 * 60 + 25) return 5000;
  return states.includes("waiting") ? 15000 : 60000;
}

// 开盘时点决定何时开放计划回填。成交日收盘记录发布后，即使没有买卖信号也要重算。
export function planOpensAt(day: string) {
  return Date.parse(day + "T09:25:00+08:00");
}

export function fillAction(day: string, latestClose?: string) {
  return day && latestClose && day <= latestClose ? "补录" : "录入";
}

// 策略按标的调整目标，券商按资金来源委托和核对。
export type PlanOrder = Pick<Signal, "symbol" | "name" | "market" | "side" | "qty" | "limit" | "funding" | "parts">;
export function executionSignals(signals: Signal[]): Signal[];
export function executionSignals(signals: PlanOrder[]): PlanOrder[];
export function executionSignals(signals: PlanOrder[]) {
  return signals.flatMap((s) =>
    s.side === "买入" && s.parts?.length && s.funding === "分笔买入"
      ? s.parts.map((part) => ({ ...s, ...part, parts: undefined, reserved: undefined }))
      : [s],
  );
}

type OrderSide = { side: string; funding?: string | null; financing_amount?: string | null };

export function orderLabel(order: OrderSide) {
  if (order.side !== "买入") return order.side;
  if (order.funding) return order.funding;
  if (order.financing_amount == null) return order.side;
  return Number(order.financing_amount) > 0 ? "融资买入" : "现金买入";
}

export function orderKey(order: OrderSide & { symbol: string }) {
  const label = orderLabel(order);
  return order.symbol.split(".")[0] + "/" + (label === "买入" ? "现金买入" : label);
}

// 旧版重算记录的 execution 是当时委托，只供历史对照。
export function daySignals(day: Day): Signal[] {
  return executionSignals(day.issued || day.backfilled ? day.signals : day.execution ?? day.signals);
}

export type ComparisonProof = {
  digest: string;
  backtest_id: string;
  title: string;
  version: string;
  start: string;
  end: string;
  strategy: string;
  reason?: string;
  paper_days?: number;
  paper_end?: string;
  paper_equity?: number;
};

type OrderFill = Pick<RecordedTrade, "symbol" | "side" | "qty" | "financing_amount">;
export function matchedQuantity(order: PlanOrder, trades: OrderFill[]) {
  const key = orderKey(order);
  return trades.reduce((qty, trade) => orderKey(trade) === key ? qty + trade.qty : qty, 0);
}

export type ScheduleEvent = {
  at: string;
  kind: "auction" | "warning" | "cutoff" | "weekly" | "close" | "recovery";
};

export type Summary = {
  signal_status?: SignalStatus | null;
  awaiting_close?: { day: string; posting: string };
  overview?: {
    opening_flow: number | null;
    closes: [string, number | null, number | null][];
    cash: number | null;
    debt: number | null;
    positions: Pick<Holding, "symbol" | "market" | "name" | "qty">[] | null;
    checked: boolean | null;
    signals: PlanOrder[];
    reference_signals?: PlanOrder[];
    trades: OrderFill[];
  };
  signal_timing?: {
    schedule?: ScheduleEvent[];
    updated_at: string | null;
    updated_kind: "auction" | "close";
    next_at: string | null;
    next_kind: "auction" | "close" | null;
  } | null;
  financing_pct?: number;
  fee_account?: "ordinary" | "credit";
  financing_locked_until?: string;
  financing?: { target: number; planned?: number; excess: number; room: number };
  phase?: number;
  admission?: ComparisonProof | null;
  version?: number;
  paused?: boolean;
  simulation_start?: string;
  series: [string, number, boolean][];
  capital: number;
  count: number;
  skipped?: number;
  holdings?: number;
  buys?: number;
  sells?: number;
  expired?: boolean;
  checked?: string;
  error?: string;
  due?: string;
  id: string;
  created: string;
  stopped?: string | null;
  active: boolean;
  delisted?: boolean;
  bound?: boolean;
  mode: Mode;
  strategy: string;
  account_id: string | null;
};
export type BrokerReceipt = {
  trade_ref?: string | null;
  traded_at?: string;
  external_id?: string;
  market?: string;
  corrected?: boolean;
  commission?: string;
  tax?: string;
  transfer_fee?: string;
  other_fee?: string;
};
export type RecordedTrade = BrokerReceipt & {
  name?: string | null;
  financing_amount?: string | null;
  symbol: string;
  side: string;
  qty: number;
  price: number;
  fee: number;
};
export type Run = Summary & {
  signal_replay?: { start: string; end: string; count: number; recorded: string };
  auction_budget?: { cash: number; loan: number; checked: boolean };
  reference_capital?: number;
  target_day?: string;
  start_on?: string;
  opening_flow?: number;
  archived_trades?: Record<string, RecordedTrade[]>;
  archive_error?: string;
  sync_basis?: {
    posting: string;
    confirmed_at: string;
    calculated_at: string;
    close_day: string;
    due: string;
    trade_day?: string | null;
  };
  original?: Signal[];
  reference_signals?: Signal[];
  changes?: Record<string, Signal | null>;
  rules?: Rules;
  interventions?: Intervention[];
  rebuild?: boolean;
  review_changes?: boolean;
  checked?: string;
  capital: number;
  equity: number;
  positions: Holding[];
  cash: number;
  debt: number;
  interest: number;
  signals: Signal[];
  due?: string;
  rounds: number;
  fills: Fill[];
  days: Day[];
  error?: string;
  reason: string;
  expired?: boolean;
  basis?: { balance: number; cash: number; debt: number; credit: number };
  actual?: {
    batch?: string | null;
    as_of?: string | null;
    pending_id?: string | null;
    debt?: number;
    credit?: number;
    financing_limit?: number | null;
    financing_room?: number;
    net_flow?: number;
    limits?: { day: string; limit: number; batch: string }[];
    flows?: { day: string; amount: number; batch: string }[];
    broker?: { date: string; current: boolean; credit?: number; contracts?: import("../decisions/financing-contracts").Contract[] | null; unpaid_interest?: number; interest_offset?: number } | null;
    posting?: string | null;
    confirmed_at?: string | null;
    trade_day?: string | null;
    report_days?: string[];
    trades_by_day?: Record<string, RecordedTrade[]>;
    trades?: RecordedTrade[];
    account: string;
    portfolio: string;
    cash: number;
    balance: number;
    positions: Holding[];
  };
};
export type Workspace = {
  coverage?: { start: string; end: string; today: string };
  benchmarks: Benchmark[];
  accounts: { id: string; name: string; portfolio: string; cash: string }[];
  runs: Summary[];
  run: Run | null;
};
export const money = (v: number) =>
  v.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const pct = (v: number) => (v * 100).toFixed(2) + "%";
export const signed = (v: number) => (v > 0 ? "+" : "") + pct(v);
export function results(run: Run) {
  let high = run.capital,
    drawdown = 0;
  const points = run.days.map(({ day, equity }) => {
    high = Math.max(high, equity);
    drawdown = Math.max(drawdown, high ? 1 - equity / high : 0);
    return [day, equity] as [string, number];
  });
  return { points, drawdown, gain: run.capital ? run.equity / run.capital - 1 : 0 };
}

export function compare<T extends Pick<Summary, "capital" | "series" | "strategy" | "id" | "error">>(
  runs: T[],
  common: boolean,
  range?: { start: string; end: string },
) {
  const start =
    range?.start ??
    (common
      ? runs
          .map((r) => r.series[0]?.[0] ?? "9999")
          .sort()
          .at(-1)
      : undefined);
  const end = range?.end ?? (common ? runs.map((r) => r.series.at(-1)?.[0] ?? "").sort()[0] : undefined);
  return runs.map((run) => {
    const series = run.series.filter(([day]) => (!start || day >= start) && (!end || day <= end));
    // 用区间首日前的权益作为基准，计入首个交易日的盈亏。
    const base = (start ? run.series.filter(([day]) => day < start).at(-1)?.[1] : undefined) ?? run.capital;
    let previous = base,
      peak = base,
      drawdown = 0;
    const returns: number[] = [];
    const underwater: [string, number][] = [];
    const points: [string, number][] = series.map(([day, equity]) => {
      if (previous > 0) returns.push(equity / previous - 1);
      previous = equity;
      peak = Math.max(peak, equity);
      drawdown = Math.max(drawdown, 1 - equity / peak);
      underwater.push([day, equity / peak - 1]);
      return [day, equity / base];
    });
    const n = returns.length;
    const mean = returns.reduce((a, b) => a + b, 0) / (n || 1);
    const variance = n > 1 ? returns.reduce((a, b) => a + (b - mean) ** 2, 0) / (n - 1) : 0;
    const duration = points.length
      ? (Date.parse(points[points.length - 1][0]) - Date.parse(points[0][0])) / 86400000 + 1
      : 0;
    const ddr = run.strategy.startsWith("DDR-");
    // 红利历史首日为空仓起点，之后才有可计入年化的收益。
    const intervals = n - (series[0] === run.series[0] ? 1 : 0);
    const annual = run.strategy.startsWith("DIV-")
      ? intervals > 0 && previous > 0 ? (previous / base) ** (252 / intervals) - 1 : null
      : ddr
      ? n > 0 && n === points.length
        ? (previous / base) ** (252 / n) - 1
        : null
      : duration >= 30 && previous > 0
        ? (previous / base) ** (365.25 / duration) - 1
        : null;
    const volatility = n > 1 ? Math.sqrt(variance * 252) : null;
    const sharpe = n === points.length && variance > (ddr ? 0 : 1e-24) ? mean * Math.sqrt(252 / variance) : null;
    return {
      run,
      points,
      annual,
      volatility,
      underwater,
      drawdown,
      sharpe,
      gain: previous / base - 1,
      profit: previous - base,
      replayed: series.filter((s) => s[2]).length,
    };
  });
}

export type Rules = { budget: number; loss: number; take: number; days: number };
export type ControlState = {
  fee_account?: "credit" | "ordinary";
  financing_pct?: number;
  strategy: string;
  account_id: string;
  rules: Rules;
  paused: boolean;
  changes: Record<string, Signal | null>;
};
export type Intervention = {
  version: number;
  at: string;
  reason: string;
  actor: string;
  action: "fee_account" | "financing" | "switch" | "restart" | "configure" | "pause" | "resume" | "adjust" | "skip" | "restore" | "exit" | "rebuild";
  symbol?: string;
  due?: string;
  before: ControlState;
  after: ControlState;
  original: Signal[];
};

export const strategyFamilies = [{ value: "dividend", label: dividendSeries }];
export function strategyFamily(code: string) {
  return code.startsWith("DDR-") ? "ddr" : code.startsWith("DIV-") ? "dividend" : "base";
}

export const dividendMarginCodes = ["DIV-G4-HF", "DIV-G4-J40"];
export const dividendCodes = listedDividends;

export function financingPercent(code: string) {
  if (dividendMarginCodes.includes(code)) return 100;
  return code.startsWith("F") ? 50 : 0;
}

// 策略规则决定是否展示融资功能，账户类型另行决定佣金费率。
export function usesFinancing(run: Pick<Summary, "strategy" | "fee_account">) {
  return run.fee_account !== "ordinary" && financingPercent(run.strategy) > 0;
}
