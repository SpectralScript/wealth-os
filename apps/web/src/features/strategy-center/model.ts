import { resonanceSeries } from "@/features/resonance/model";
import { eventLink, stockSymbol, weeklyCode, weeklyName, weeklyReason } from "@/features/signals/context";
import { todayChinaIsoDate } from "@/lib/time";
import { opportunityStates } from "@/features/research/daily/opportunity-labels";
import type { OpenApiSchemas } from "@/types/openapi.generated";

export const path = "/api/v1/strategy-center";
export const sections = [
  { key: "catalog", label: "我的策略" },
  { key: "signals", label: "今日信号" },
  { key: "portfolios", label: "策略组合" },
  { key: "validation", label: "验证与比较" },
].map((s) => ({ ...s, href: "/strategies/" + s.key }));
export type Plan = Required<OpenApiSchemas["Plan"]>;
export type Portfolio = {
  id: string;
  revision: number;
  digest: string;
  engine: string;
  history: string;
  status: "ready" | "archived";
  rule_id?: string;
  created: string;
  plan: Plan;
  reviews: {
    reference?: { flows?: Record<string, number>; symbol?: string; code?: string; due?: string };
    decision_id?: string;
    action: string;
    note: string;
    at: string;
  }[];
};
type Order = { symbol: string; day: string; due: string; side: string; qty: number; reason: string };
type Position = { symbol: string; industry: string; qty: number; cost: number; close: number };
type Run = {
  generated?: string;
  id: string;
  mode: "live";
  strategy: string;
  error?: string;
  paused: boolean;
  expired: boolean;
  due?: string;
  reason: string;
  account_id?: string;
  positions: Position[];
  signals: Order[];
  original?: Order[];
};
export type Center = {
  registry?: { code: string; selection: string; source: string; allocation: string; financing: boolean }[];
  boards: OpenApiSchemas["SubStrategyRead"][];
  benchmarks: Record<string, string>;
  versions: { id: string; name: string; version: string; enabled: boolean; artifact: string }[];
  runs: Run[];
  portfolios: Portfolio[];
  as_of: string;
  research: {
    id: string;
    symbol: string;
    code: string;
    title: string;
    observed?: string | null;
    state?: keyof typeof opportunityStates;
    updated: string;
  }[];
  decisions: {
    id: string;
    account: string;
    portfolio: string;
    at: string;
    name: string;
    current: boolean;
    symbol?: string;
    choice: "approved" | "deferred" | "rejected";
    result: "completed" | "partial" | "not_executed" | "deviated" | null;
  }[];
  studies: {
    id: string;
    project: string;
    title: string;
    origin: string;
    start: string;
    end: string;
    report: OpenApiSchemas["FusionReportRead"];
  }[];
};
type Candidate = { symbol: string; weight: number };
type Day = {
  risk?: {
    gross: number;
    overlap_value: number;
    overlap_ratio: number | null;
    stock_max: number | null;
    industry_max: number | null;
    shock: number;
    breaches: string[];
    symbols: Record<string, number>;
  };
  rolling?: number;
  net_transfers?: number;
  drawdown?: number;
  filter?: { before: Candidate[]; after: Candidate[]; market_allowed: boolean };
  day: string;
  cash: number;
  debt: number;
  equity: number;
  positions: Position[];
  signals: Order[];
  reason: string;
  replayed: boolean;
  source: string;
};
export type Account = {
  capital: number;
  equity: number;
  days: Day[];
  fills: {
    day: string;
    symbol: string;
    side: string;
    qty: number;
    price: number | null;
    fee: number;
    status: string;
  }[];
};
export type Summary = {
  label: string;
  net: number;
  drawdown: number;
  worst: number | null;
  costs: number;
  overlap: number;
  opposed: number;
  count: number;
  turnover: number;
  reserve: number;
  timely?: number;
  breach_days?: number;
  analysis?: {
    monthly: Record<string, number | null>;
    risk: Record<string, number | null>;
    pairs: { a: string; b: string; returns: number | null; drawdowns: number | null }[];
  };
  daily: Day[];
};
export type Detail = Portfolio & {
  trades?: {
    day: string;
    decision: string;
    symbol: string;
    qty: string;
    price: string;
    side: string;
    posting: string;
    row: number;
  }[];
  replay: {
    regimes?: Record<string, { count: number; total: number; positive: number }>;
    experiments?: (Summary & { blocked?: string })[];
    filters?: {
      before: number;
      after: number;
      removed: number;
      reduced: number;
      sources: number;
      first_difference?: string;
    };
    start: string;
    end: string;
    benchmark: number;
    comparisons: Summary[];
    accounts: Record<string, Account>;
  };
  forward?: {
    pilot?: {
      missed: number;
      avoided: number;
      pending: number;
      groups: Record<string, { known: number; selected: number; closed: number; profit: number }>;
      samples: {
        symbol: string;
        due: string;
        choice?: string;
        profit: number | null;
        weekly?: boolean;
        research?: boolean;
      }[];
    };
    start: string;
    summary: Summary;
    accounts: Record<string, Account>;
  };
};
export function runLink(run: Run) {
  return "/portfolio/resonance?mode=live&identity=" + run.id;
}
export function runLabel(run: Run) {
  return "实盘跟踪" + (run.account_id ? " · " + run.account_id.slice(0, 6) : "");
}
export type Signal = {
  symbol: string;
  code: string;
  source: string;
  scope: string;
  side: string;
  day: string;
  due?: string;
  reason: string;
  href: string;
  qty?: number;
  blocked?: string;
  mode?: Run["mode"];
  generated?: string;
  updated?: string;
  identity?: string;
  version?: number;
  account?: string;
  run?: string;
  name?: string;
};
export function localDay(value?: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return undefined;
  return todayChinaIsoDate(new Date(value));
}

export function opinions(data: Center, weekly?: OpenApiSchemas["MarketAnomaliesRead"]) {
  const list: Signal[] = data.research.map((r) => ({
    identity: "research:" + r.id,
    symbol: stockSymbol(r.symbol),
    code: r.code,
    source: "主观研究",
    scope: "日常研究",
    side: r.state ? (opportunityStates[r.state] ?? "研究中") : "研究中",
    day: localDay(r.observed) ?? "时间待核对",
    generated: r.observed ?? undefined,
    updated: r.updated,
    blocked: localDay(r.observed) ? undefined : "缺少观察时间",
    reason: r.title,
    href: "/research/daily?opportunity=" + encodeURIComponent(r.id),
  }));
  if (
    weekly?.trade_date &&
    ["ready", "partial"].includes(weekly.status) &&
    weekly.rules.some((rule) => rule.code === weeklyCode)
  ) {
    for (const r of weekly.items ?? []) {
      const symbol = stockSymbol(r.symbol);
      list.push({
        identity: [weeklyCode, symbol, weekly.trade_date, weekly.updated_at].join(":"),
        symbol,
        name: r.name,
        code: "周线",
        source: weeklyName,
        version: weekly.rule_version ?? undefined,
        scope: weeklyName,
        side: !r.weekly_pullback
          ? "阶段待核对"
          : r.weekly_pullback.stage === "confirmed"
            ? "反弹确认"
            : "回踩观察",
        day: weekly.trade_date,
        generated: weekly.updated_at ?? undefined,
        blocked:
          weekly.status === "partial"
            ? "扫描不完整"
            : !r.weekly_pullback || !weekly.updated_at
              ? "依据待核验"
              : undefined,
        reason: weeklyReason(r),
        href: eventLink(symbol, weekly.trade_date, weeklyCode, weekly.updated_at),
      });
    }
  }
  const labels = data.runs.map((run) => runLabel(run));
  const owners = new Map<string, Set<string>>();
  data.runs.forEach((r, i) => {
    const ids = owners.get(labels[i]) ?? new Set<string>();
    ids.add(r.account_id || r.id);
    owners.set(labels[i], ids);
  });
  for (const [index, r] of data.runs.entries()) {
    const label = labels[index];
    const scope = (owners.get(label)?.size ?? 0) > 1 ? label + " · " + (r.account_id || r.id) : label;
    const blocked = r.error || (r.paused ? "暂停" : r.expired ? "已过期" : undefined);
    for (const order of r.signals?.length ? r.signals : blocked ? (r.original ?? []) : []) {
      const symbol = stockSymbol(order.symbol);
      const expiry = Date.parse(order.due + "T09:25:00+08:00");
      const asOf = Date.parse(data.as_of);
      const expired = asOf >= expiry;
      list.push({
        ...order,
        symbol,
        code: r.strategy,
        mode: r.mode,
        run: r.id,
        account: r.account_id,
        identity: JSON.stringify([
          r.mode,
          r.id,
          r.account_id,
          r.strategy,
          symbol,
          order.day,
          order.due,
          order.side,
          order.qty,
          order.reason,
        ]),
        generated: r.generated,
        source: resonanceSeries,
        scope,
        href: runLink(r),
        blocked:
          blocked ||
          (expired
            ? "已过期"
            : !order.due
              ? "缺少截止日"
              : !Number.isFinite(expiry) || !Number.isFinite(asOf)
                ? "时间待核验"
                : r.mode === "live" && !r.account_id
                  ? "账户待核验"
                  : undefined),
      });
    }
  }
  return [...new Map(list.map((item) => [item.identity, item])).values()];
}

export const tracks = ["实盘", "研究", "观察"] as const;
export function track(row: Signal) {
  return row.mode === "live" ? "实盘" : row.source === "主观研究" ? "研究" : "观察";
}

export function inWindow(row: Signal, asOf: string) {
  const today = localDay(asOf);
  if (!today) return false;
  if (row.mode) return !row.blocked || row.day === today || row.due === today || row.blocked === "账户待核验";
  return row.day === today || localDay(row.updated) === today;
}

function owner(row: Signal) {
  return row.mode === "live" ? row.account : row.run;
}

export function grouped(rows: Signal[], visible: (row: Signal) => boolean = () => true) {
  const buckets = new Map<string, Signal[]>();
  for (const row of rows) {
    const items = buckets.get(row.symbol) ?? [];
    items.push(row);
    buckets.set(row.symbol, items);
  }
  return Array.from(buckets, ([symbol, all]) => {
    const items = all.filter(visible);
    const active = all.filter(
      (i) => !i.blocked && i.due && i.mode && owner(i) && ["买入", "卖出"].includes(i.side),
    );
    const shown = active.filter(visible);
    const opposite = (a: Signal, b: Signal) => a.side !== b.side && a.due === b.due;
    const conflict = shown.some((a) =>
      active.some((b) => opposite(a, b) && a.mode === b.mode && owner(a) === owner(b)),
    );
    const divergence = shown.some((a) =>
      active.some((b) => opposite(a, b) && (a.mode !== b.mode || owner(a) !== owner(b))),
    );
    const sharedDay = items.some(
      (a) => !a.blocked && all.some((b) => !b.blocked && a.source !== b.source && a.day === b.day),
    );
    const live = shown.filter((i) => i.mode === "live");
    const rank = conflict
      ? 0
      : items.some((i) => i.mode === "live" && i.blocked)
        ? 1
        : live.some((i) => i.side === "卖出")
          ? 2
          : live.length
            ? 3
            : 4;
    return {
      symbol,
      items,
      conflict,
      divergence,
      rank,
      sharedDay,
      hidden: all.length - items.length,
      sources: new Set(items.filter((i) => !i.blocked).map((i) => i.source)).size,
      status: conflict
        ? "同范围冲突"
        : live.some((i) => i.side === "卖出")
          ? "实盘退出"
          : live.length
            ? "待核对"
            : items.every((i) => i.blocked)
              ? "不可用"
              : items.some((i) => track(i) === "研究")
                ? "研究"
                : "观察",
    };
  })
    .filter((group) => group.items.length)
    .sort((a, b) => a.rank - b.rank);
}
