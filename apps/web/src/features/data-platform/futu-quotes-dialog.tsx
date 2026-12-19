"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { FutuMarketDepthLayout } from "@/features/market/futu-market-depth";
import { FutuMarketSessionBadge, FutuMinuteAvailabilityNote, FutuMinuteChart, useFutuMinuteAvailability, useFutuMinuteChartPreferences } from "@/features/market/futu-minute-chart";
import { MarketChartAdjustmentControl, marketAdjustmentLabels } from "@/features/market/market-chart-adjustment";
import { MarketChartPeriodControl, type MarketMinutePeriod } from "@/features/market/market-chart-period";
import { MarketQuoteChart } from "@/features/market/market-quote-chart";
import { defaultMarketTrend } from "@/features/market/market-trend-settings";
import { getJson } from "@/lib/api/core";
import { shiftIsoDateMonths, todayChinaIsoDate } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Adjustment = OpenApiSchemas["FutuDailyBarsRead"]["adjustment"];

const quotedPrice = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });

export function FutuQuotesDialog() {
  const stockLabel = useStockLabel();
  const { accessToken } = useSession();
  const [symbol, setSymbol] = useState("HK.00700");
  const [adjustment, setAdjustment] = useState<Adjustment>("forward_adjusted");
  const [minuteMode, setMinuteMode] = useState<MarketMinutePeriod | null>(null);
  const [trend, setTrend] = useState(defaultMarketTrend);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const minutePreferences = useFutuMinuteChartPreferences();
  const quote = useMutation({
    mutationFn: (code: string) => getJson<OpenApiSchemas["FutuSnapshotsRead"]>(
      `/api/v1/market-monitor/futu/snapshots?${new URLSearchParams({ symbol: code })}`, accessToken,
    ),
  });
  const history = useMutation({
    mutationFn: (request: { code: string; adjustment: Adjustment }) => {
      const end = todayChinaIsoDate();
      const query = new URLSearchParams({ start: shiftIsoDateMonths(end, -3), end, adjustment: request.adjustment });
      return getJson<OpenApiSchemas["FutuDailyBarsRead"]>(
        `/api/v1/market-monitor/futu/daily-bars/${encodeURIComponent(request.code)}?${query}`, accessToken,
      );
    },
  });
  const pending = quote.isPending || history.isPending;
  const latest = quote.data?.rows[0];
  const availability = useFutuMinuteAvailability(latest?.symbol ?? "");
  const minuteSymbol = availability.data?.symbol;
  const minuteKind = availability.data?.kind;

  return <Dialog onOpenChange={(open) => {
    if (!open) {
      setMinuteMode(null);
      setDetailsOpen(false);
      quote.reset();
      history.reset();
    }
  }}>
    <DialogTrigger asChild><Button type="button" size="sm" variant="outline">查看富途行情</Button></DialogTrigger>
    <DialogContent size="analysis">
      <DialogHeader>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <DialogTitle>富途行情</DialogTitle>
          <FutuMarketSessionBadge availability={availability} />
        </div>
        <DialogDescription>查询行情快照，查看日K和分钟K。分钟K可切换为分时走势。</DialogDescription>
      </DialogHeader>
      <form onSubmit={(event) => {
        event.preventDefault();
        const code = symbol.trim().toUpperCase();
        if (!code || pending || !accessToken) return;
        setMinuteMode(null);
        setDetailsOpen(false);
        minutePreferences.setHistoryStart(undefined);
        minutePreferences.viewport.current = null;
        quote.mutate(code);
        history.mutate({ code, adjustment });
      }}>
        <FieldGroup className="flex flex-row flex-wrap items-start gap-2">
          <Field className="w-52 max-w-full gap-1">
            <FieldLabel htmlFor="futu-quote-symbol">证券代码</FieldLabel>
            <Input id="futu-quote-symbol" aria-describedby="futu-code-help" maxLength={32} required
              value={symbol} onChange={(event) => setSymbol(event.target.value)} />
            <FieldDescription id="futu-code-help">例如 HK.00700、US.AAPL、SH.600000。</FieldDescription>
          </Field>
          <div className="flex flex-wrap gap-2 pt-5">
            <MarketChartAdjustmentControl value={adjustment} onChange={(next) => {
              setAdjustment(next);
              if (latest && !minuteMode) history.mutate({ code: latest.symbol, adjustment: next });
            }} />
            <Button type="submit" size="sm" disabled={pending || !accessToken}>查询行情</Button>
          </div>
        </FieldGroup>
      </form>
      {quote.isPending ? <LoadingState inline>正在读取富途行情快照…</LoadingState> : null}
      {quote.error ? <DataPlatformErrorState error={quote.error} /> : null}
      {latest ? <FactGrid facts={[
        { label: "标的", value: [latest.name, latest.symbol].filter(Boolean).join(" · ") },
        { label: "最新价格", value: latest.last === null ? "—" : quotedPrice.format(latest.last) },
        { label: "来源报价时间", value: new Date(latest.observed_at).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai" }) + " 北京时间" },
      ]} /> : quote.isSuccess ? <EmptyState title="富途未返回该标的的行情快照" /> : null}
      {latest ? <InlineGroup>
        <MarketChartPeriodControl value="day" available={["day"]} compact onChange={() => {
          setMinuteMode(null);
          if (history.data?.adjustment !== adjustment) history.mutate({ code: latest.symbol, adjustment });
        }} minutes={{ value: minuteMode, onChange: setMinuteMode, disabled: !minuteSymbol || !minuteKind }} />
        <FutuMinuteAvailabilityNote availability={availability} />
      </InlineGroup> : null}
      <FutuMarketDepthLayout symbol={minuteSymbol ?? undefined} kind={minuteKind ?? undefined}
        active={Boolean(latest)} session={availability.data?.session}>
      {minuteMode && minuteSymbol && minuteKind ?
        <FutuMinuteChart key={minuteSymbol} symbol={minuteSymbol} kind={minuteKind} mode={minuteMode}
          onModeChange={setMinuteMode} adjustment={minuteKind === "index" ? "raw" : adjustment} showRaw={() => setAdjustment("raw")}
          trend={trend} onTrendChange={setTrend} preferences={minutePreferences}
          details={{ open: detailsOpen, onOpenChange: setDetailsOpen }} session={availability.data?.session} /> : <>
      {history.isPending ? <LoadingState inline>正在读取富途日 K 线…</LoadingState> : null}
      {history.error ? <DataPlatformErrorState error={history.error} /> : null}
      {history.data?.rows.length ? <div className="flex flex-col gap-1">
        <p className="text-xs text-muted-foreground">{stockLabel(history.data.symbol)} · 日 K 线 · {marketAdjustmentLabels[history.data.adjustment]}</p>
        <MarketQuoteChart key={`${history.data.symbol}:${history.data.adjustment}`}
          rows={history.data.rows} mode="price" priceDecimals={4}
          details={{ label: "交易日明细", open: detailsOpen, onOpenChange: setDetailsOpen, originalCurrency: true }} />
      </div>
        : history.isSuccess ? <EmptyState title="所选区间暂无富途日 K 线" /> : null}
      </>}
      </FutuMarketDepthLayout>
    </DialogContent>
  </Dialog>;
}
