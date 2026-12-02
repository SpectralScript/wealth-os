"use client";

import { useQuery } from "@tanstack/react-query";
import { Columns3 } from "lucide-react";
import { useId, useState, useSyncExternalStore } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { TableCell } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatMarketNumber, formatMarketPercent, marketTone, readMarketEquitySnapshot } from "./market-monitor-client";

export type EquityQuote = OpenApiSchemas["MarketEquitySnapshotRow"];
type Snapshot = OpenApiSchemas["MarketEquitySnapshotRead"];
type Include = OpenApiSchemas["MarketEquitySnapshotRequest"]["include"];
type Metric = keyof EquityQuote | "weight";
type Display = "price" | "signedPrice" | "percent" | "signedPercent" | "amount" | "shares" | "multiple";

const metricGroups = {
  成分: { weight: ["权重", "percent"] },
  行情: {
    close: ["最新价", "price"], return_ratio: ["涨跌幅", "signedPercent"], change_cny: ["涨跌额", "signedPrice"],
    open: ["开盘价", "price"], high: ["最高价", "price"], low: ["最低价", "price"],
    previous_close: ["昨收", "price"], amplitude: ["振幅", "percent"],
    amount_cny: ["成交额", "amount"], volume_shares: ["成交量", "shares"],
  },
  交易与规模: {
    turnover_rate: ["换手率", "percent"], turnover_rate_f: ["自由流通换手率", "percent"], volume_ratio: ["量比", "multiple"],
    total_mv: ["总市值", "amount"], circ_mv: ["流通市值", "amount"],
    total_share: ["总股本", "shares"], float_share: ["流通股本", "shares"], free_share: ["自由流通股本", "shares"],
  },
  估值与分红: {
    pe_ttm: ["市盈率 TTM", "multiple"], pe: ["静态市盈率", "multiple"], pb: ["市净率", "multiple"],
    ps_ttm: ["市销率 TTM", "multiple"], ps: ["静态市销率", "multiple"],
    dv_ttm: ["股息率 TTM", "percent"], dv_ratio: ["股息率", "percent"],
  },
} as const satisfies Record<string, Partial<Record<Metric, readonly [string, Display]>>>;

const groups = Object.entries(metricGroups).map(([label, group]) => ({
  label,
  metrics: (Object.entries(group) as [Metric, readonly [string, Display]][]).map(([id, [name, format]]) => ({ id, label: name, format })),
}));
const defaults: readonly Metric[] = ["weight", "close", "return_ratio", "amount_cny", "turnover_rate"];
const compact = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 2 });
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signed = new Set<Display>(["signedPrice", "signedPercent"]);
const formatters: Record<Display, (value: number) => string> = {
  price: value => formatMarketNumber(value),
  signedPrice: value => formatMarketNumber(value, true),
  percent: value => ratio.format(value),
  signedPercent: value => formatMarketPercent(value),
  amount: value => `${compact.format(value)}元`,
  shares: value => `${compact.format(value)}股`,
  multiple: value => `${formatMarketNumber(value)}倍`,
};

const preferencesEvent = "wealth-os:constituent-columns";
const noPreferences = () => null;
function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(preferencesEvent, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(preferencesEvent, onChange);
  };
}

export function useConstituentColumns(scope: "index" | "group", weightLabel?: string) {
  const { user } = useSession();
  const key = `${preferencesEvent}:${scope}:${user?.id ?? "anonymous"}:v1`;
  const stored = useSyncExternalStore(subscribe, () => {
    try { return window.localStorage.getItem(key); } catch { return null; }
  }, noPreferences);
  const [fallback, setFallback] = useState<{ key: string; value: readonly string[] }>();
  const selected = new Set(fallback?.key === key ? fallback.value : stored == null ? defaults : stored.split(","));
  const available = groups.map(group => ({
    label: group.label,
    metrics: group.metrics.flatMap(metric => metric.id !== "weight" ? [metric] :
      weightLabel ? [{ ...metric, label: weightLabel }] : []),
  })).filter(group => group.metrics.length);
  const metrics = available.flatMap(group => group.metrics).filter(metric => selected.has(metric.id));

  function update(value: readonly Metric[]) {
    try {
      window.localStorage.setItem(key, value.join(","));
      window.dispatchEvent(new Event(preferencesEvent));
    } catch {
      setFallback({ key, value });
    }
  }

  const quotes = metrics.some(metric => metric.id in metricGroups.行情);
  const indicators = metrics.some(metric => metric.id in metricGroups.交易与规模 || metric.id in metricGroups.估值与分红);
  const include: Include = quotes && indicators ? "all" : quotes ? "quotes" : indicators ? "indicators" : undefined;

  return {
    metrics,
    include,
    menu: <ConstituentColumnPicker groups={available} selected={selected} onChange={(id, checked) => {
      const next = new Set(selected);
      if (checked) next.add(id);
      else next.delete(id);
      update(groups.flatMap(group => group.metrics).map(metric => metric.id).filter(id => next.has(id)));
    }} onAll={() => update([...new Set([...available.flatMap(group => group.metrics.map(metric => metric.id)),
      ...(selected.has("weight") ? ["weight" as const] : [])])])} onReset={() => update(defaults)} />,
  };
}

function ConstituentColumnPicker({ groups, selected, onChange, onAll, onReset }: {
  groups: { label: string; metrics: { id: Metric; label: string }[] }[];
  selected: ReadonlySet<string>;
  onChange: (id: Metric, checked: boolean) => void;
  onAll: () => void;
  onReset: () => void;
}) {
  const id = useId();
  return <Popover>
    <PopoverTrigger asChild><Button type="button" variant="outline" size="sm">
      <Columns3 aria-hidden="true" />显示列
    </Button></PopoverTrigger>
    <PopoverContent align="end" collisionPadding={12} aria-label="成分股显示列"
      className="grid w-[min(90vw,30rem)] gap-3 p-3">
      <div className="flex flex-wrap justify-between gap-2">
        <p className="self-center text-sm font-semibold">显示列</p>
        <div className="flex gap-1">
          <Button type="button" variant="ghost" size="sm" onClick={onAll}>全部显示</Button>
          <Button type="button" variant="ghost" size="sm" onClick={onReset}>恢复默认</Button>
        </div>
      </div>
      <div className="grid max-h-[min(56dvh,24rem)] gap-3 overflow-y-auto px-1 pb-1">
        {groups.map(group => <FieldSet key={group.label} className="min-w-0 gap-2">
          <FieldLegend variant="label" className="mb-1 text-xs text-muted-foreground">{group.label}</FieldLegend>
          <FieldGroup className="grid grid-cols-2 gap-x-3 gap-y-2 sm:grid-cols-3">
            {group.metrics.map(metric => <Field key={metric.id} orientation="horizontal" className="items-start gap-2">
              <Checkbox id={`${id}-${metric.id}`} checked={selected.has(metric.id)} onCheckedChange={value => onChange(metric.id, value === true)} />
              <FieldLabel htmlFor={`${id}-${metric.id}`} className="text-xs leading-snug">{metric.label}</FieldLabel>
            </Field>)}
          </FieldGroup>
        </FieldSet>)}
      </div>
    </PopoverContent>
  </Popover>;
}

export function canReadEquityQuote(symbol: string) {
  return /^(?!900\d{3}\.SH$|2\d{5}\.SZ$)\d{6}\.(SH|SZ|BJ)$/.test(symbol);
}

export function useConstituentSnapshot(symbols: readonly string[], include: Include,
  tradeDate?: string, enabled = true) {
  const { accessToken, user } = useSession();
  return useQuery({
    queryKey: ["market-equity-snapshot", user?.id, tradeDate, include, symbols],
    queryFn: ({ signal }) => readMarketEquitySnapshot(accessToken!, {
      symbols: [...symbols], include, trade_date: tradeDate,
    }, signal),
    enabled: Boolean(enabled && accessToken && include && symbols.length),
    staleTime: 5 * 60_000,
    retry: false,
  });
}

const statusText = {
  permission: "TuShare 暂无接口权限", unconfigured: "TuShare 尚未启用",
  empty: "该交易日暂无数据", unavailable: "暂不可用",
} as const;

export function ConstituentSnapshotStatus({ data, fetching, failed, retry, dateLabel = true }: {
  data?: Snapshot; fetching: boolean; failed: boolean; retry: () => void; dateLabel?: boolean;
}) {
  const issues = ([["日线", data?.quotes_status], ["每日指标", data?.indicators_status]] as const)
    .flatMap(([label, status]) => status && status !== "ok" ? [`${label} · ${statusText[status]}`] : []);
  if (!data && !fetching && !failed) return null;
  return <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
    <p role="status" className="flex flex-wrap gap-x-3 gap-y-1">
      {dateLabel && data?.trade_date ? <span>TuShare 基准日 <time dateTime={data.trade_date}>{data.trade_date}</time></span> : null}
      {fetching ? <span>正在读取成分行情…</span> : null}
      {failed ? <span>成分行情读取失败</span> : null}
      {issues.map(issue => <span key={issue}>{issue}</span>)}
    </p>
    {failed || data?.quotes_status === "unavailable" || data?.indicators_status === "unavailable" ? (
      <Button type="button" variant="ghost" size="sm" className="h-7 px-1.5" onClick={retry} disabled={fetching}>重试行情</Button>
    ) : null}
  </div>;
}

export function ConstituentMetricCell({ value, format }: { value?: number | null; format: Display }) {
  return <TableCell className={cn("whitespace-nowrap text-right tabular-nums", signed.has(format) && marketTone(value ?? null))}>
    {value == null ? <span className="text-muted-foreground" title="该交易日暂无数据">—</span> : formatters[format](value)}
  </TableCell>;
}
