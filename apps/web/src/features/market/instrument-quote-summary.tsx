"use client";

import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useIsMobile } from "@/hooks/use-mobile";
import { MetricHistoryButton, type HistoryDataset, type HistorySubject, type HistoryUnit } from "@/features/metrics/metric-history";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketAmount, type MarketInstrumentTarget, type StockGroupTarget } from "./instrument-market-panels";
import { formatInstrumentPrice, formatMarketNumber, formatMarketPercent, marketTone } from "./market-monitor-client";

type Bar = OpenApiSchemas["MarketMonitorBar"];
type Valuation = OpenApiSchemas["InstrumentMarketDetailRead"];
type Metric = { key: string; label: string; unit: HistoryUnit; value?: number | null };
const concisePercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, minimumFractionDigits: 2 });
const signedFundPrice = new Intl.NumberFormat("zh-CN", {
  minimumFractionDigits: 3, maximumFractionDigits: 3, signDisplay: "exceptZero",
});
const compact = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 2 });

const valuationMetrics = {
  pe_ttm: ["市盈率 TTM", "number"],
  total_mv: ["总市值", "amount"],
  circ_mv: ["流通市值", "amount"],
  float_mv: ["流通市值", "amount"],
  turnover_rate: ["换手率", "percent"],
  pb: ["市净率", "number"],
  dv_ttm: ["股息率 TTM", "percent"],
  volume_ratio: ["量比", "number"],
} as const satisfies Record<string, readonly [string, HistoryUnit]>;

const valuationIssue = {
  empty: "暂无估值与换手数据",
  unavailable: "估值与换手数据暂不可用",
  permission: "当前数据源缺少估值权限",
  unconfigured: "估值数据源未配置",
  unsupported: "当前来源暂无估值覆盖",
};

function hasNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function InstrumentQuoteSummary({ target, bar, quote, subject, quoteStatus, quoteMethod, valuation, pending, failed, onRetry }: {
  target: MarketInstrumentTarget | StockGroupTarget;
  bar?: Bar;
  quote?: { close: number | null; trade_date: string; previous_close: number | null };
  subject: HistorySubject | HistoryDataset;
  quoteStatus: string | null;
  quoteMethod?: NonNullable<OpenApiSchemas["MarketHistoryPageRead"]["live_daily"]>["method"];
  valuation?: Valuation;
  pending: boolean;
  failed: boolean;
  onRetry: () => void;
}) {
  const isMobile = useIsMobile();
  const priceUnit = target.kind === "stock" || target.kind === "fund" ? "price" : "index";
  const price = (value: number | null) => formatInstrumentPrice(value, target.kind === "fund");
  const previousClose = quote?.previous_close;
  const close = quote?.close;
  const changeAmount = hasNumber(close) && hasNumber(previousClose) && previousClose > 0 ? close - previousClose : null;
  const ratio = changeAmount != null && previousClose ? changeAmount / previousClose : null;
  const render = (metric: Metric, text: string, history?: HistorySubject | HistoryDataset) =>
    <MetricHistoryButton className="min-h-6 whitespace-nowrap px-0 py-0 [&>svg]:hidden" subject={hasNumber(metric.value) ? history : undefined}
      metric={{ key: metric.key, label: metric.label, unit: metric.unit, chart: metric.unit === "amount" || metric.unit === "volume" ? "bar" : undefined }}>
      {text}
    </MetricHistoryButton>;
  const item = (metric: Metric, text: string, history?: HistorySubject | HistoryDataset) =>
    <div key={metric.key} className={cn("inline-flex items-baseline gap-1.5 whitespace-nowrap",
      ["total_mv", "turnover_rate", "open"].includes(metric.key) && "lg:border-l lg:pl-4")}>
      <dt className="text-muted-foreground">{metric.label}</dt>
      <dd className="font-medium">{render(metric, text, history)}</dd>
    </div>;
  const daily: Metric[] = bar ? [
    { key: "amount", label: "成交额", unit: "amount", value: bar.amount },
    { key: "volume", label: "成交量", unit: "volume", value: bar.volume },
    { key: "open", label: "今开", unit: priceUnit, value: bar.open },
    { key: "high", label: "最高", unit: priceUnit, value: bar.high },
    { key: "low", label: "最低", unit: priceUnit, value: bar.low },
    { key: "previousClose", label: "昨收", unit: priceUnit, value: bar.previous_close },
  ] : [];
  const supportsValuation = target.kind === "stock" || target.kind === "index" && target.symbol !== "881001.WI";
  const observed = valuation?.status === "ok" ? valuation.observation_date : undefined;
  const valuationHistory: HistorySubject | undefined = observed && (target.kind === "stock" || target.kind === "index")
    ? { scope: "quotes", kind: target.kind, symbol: target.symbol, name: target.name, asOf: observed } : undefined;
  const valuationValues = valuationHistory ? new Map(valuation?.fields?.map(({ code, value }) => [code, value])) : undefined;
  const valuationKeys = target.kind === "index"
    ? ["pe_ttm", "pb", "total_mv", "float_mv", "turnover_rate"] as const
    : ["pe_ttm", "pb", "dv_ttm", "total_mv", "circ_mv", "turnover_rate", "volume_ratio"] as const;
  const valuationText = failed ? valuationIssue.unavailable : valuation && valuation.status !== "ok" ? valuationIssue[valuation.status]
    : valuation?.status === "ok" && !observed ? "暂无可核对日期的估值与换手数据" : null;

  const valuationReadings = observed ? <>
    <dl aria-label="估值与换手" className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5 text-xs sm:gap-x-4">
      {valuationKeys.map((key) => {
        const [label, unit] = valuationMetrics[key];
        const indicator = valuationValues?.get(key);
        const value = hasNumber(indicator) ? indicator : null;
        const text = value == null ? "—" : unit === "amount" ? marketAmount(value) : unit === "percent"
          ? concisePercent.format(value) : `${formatMarketNumber(value)} 倍`;
        return item({ key, label, unit, value }, text, valuationHistory);
      })}
    </dl>
    {observed && observed !== quote?.trade_date ? <p className="text-xs text-muted-foreground">
      估值与换手截至 <time dateTime={observed}>{observed}</time>
    </p> : null}
  </> : null;

  return <section aria-label="标的行情摘要" className="grid min-w-0 gap-1 tabular-nums">
    <div className="flex min-w-0 flex-wrap items-baseline gap-x-5 gap-y-0.5">
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-0.5">
        <strong className={cn("inline-flex shrink-0 text-2xl font-semibold leading-none sm:text-3xl", close != null && ratio != null && marketTone(ratio))}>
          {render({ key: "close", label: "收盘价", unit: priceUnit, value: close }, price(close ?? null), subject)}
        </strong>
        {ratio != null ? <span className={cn("inline-flex items-baseline gap-2 text-sm font-semibold", marketTone(ratio))}>
          <span aria-label="涨跌额">{target.kind === "fund" && changeAmount !== null ? signedFundPrice.format(changeAmount) : formatMarketNumber(changeAmount, true)}</span>
          {render({ key: "change", label: "日涨跌幅", unit: "percent", value: ratio }, formatMarketPercent(ratio), subject)}
        </span> : null}
        {quote ? <time dateTime={quote.trade_date} className="whitespace-nowrap text-xs text-muted-foreground">
          {quote.trade_date} {quoteMethod === "futu_minutes" ? "富途分钟价" : quoteMethod === "futu_current_daily" ? "富途盘中日线" : quoteMethod === "futu_daily"
            ? "富途历史日线" : priceUnit === "price" ? "实际收盘" : "收盘"}
        </time> : null}
        {quoteStatus ? <span className="text-xs font-medium text-warning">{quoteStatus}</span> : null}
      </div>
      {daily.length ? <dl aria-label="最近交易日行情摘要"
        className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5 text-xs sm:gap-x-4">
        {daily.map((metric) => {
          const value = metric.value ?? null;
          const text = metric.unit === "amount" ? marketAmount(value) : metric.unit === "volume"
            ? value == null ? "—" : `${compact.format(value)}${target.kind === "stock" ? "股" : target.kind === "fund" ? "份" : ""}`
            : price(value);
          return item(metric, text, subject);
        })}
      </dl> : null}
    </div>
    {supportsValuation ? <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5 border-t border-border/70 pt-1">
      {observed && isMobile ? <Popover>
        <PopoverTrigger asChild><Button variant="outline" size="sm" className="gap-1">
          估值与换手
        </Button></PopoverTrigger>
        <PopoverContent aria-label="估值与换手详情" align="start" className="grid max-w-[calc(100vw-2rem)] gap-2 p-3">
          {valuationReadings}
        </PopoverContent>
      </Popover> : valuationReadings}
      {!valuation && pending ? <LoadingState inline>正在读取估值与换手</LoadingState> : null}
      {valuationText ? <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground" role="status">
        <span>{valuationText}</span>
        {failed || valuation?.status === "unavailable" ? <Button size="sm" variant="ghost" className="h-7" onClick={onRetry}>重试估值</Button> : null}
      </div> : null}
    </div> : null}
  </section>;
}
