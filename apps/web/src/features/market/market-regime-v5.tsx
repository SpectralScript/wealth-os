"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketV5Names } from "./market-mechanisms";
import { readLocalMarketRegime } from "./market-monitor-client";

type Regime = OpenApiSchemas["MarketRegimeV5Read"];
type Scope = OpenApiSchemas["ScopedRegimeRead"];
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const format = (value: number | null | undefined, units = percent) => value == null ? "待齐" : units.format(value);
const transitionNames = {
  stable: "状态延续", confirming: "切换待确认", confirmed: "切换已确认", hysteresis: "广度缓冲区",
  missing: "证据未齐", risk_override: "风险即时否决",
};
const quadrants = {
  wide_persistent: "高分化 · 高留存", wide_fast: "高分化 · 低留存",
  narrow_persistent: "低分化 · 高留存", narrow_fast: "低分化 · 低留存",
};
const ruleNames: Record<string, string> = {
  trend20: "20 日趋势方向", trend60: "60 日趋势方向", breadth20_strong: "MA20 广度达到 60%",
  industries_positive: "多数行业为正收益", industry_trend: "正趋势行业有正收益", dispersion: "行业离散度达到阈值",
  persistence: "强行业留存达到阈值", unstable_direction: "整体方向不稳定", rank_changes: "行业排名相关低",
  weak_persistence: "强行业留存偏低", prior_drawdown: "此前回撤较深", fewer_new_lows: "新低比例下降",
  breadth_repair: "市场广度改善", price_repair: "短期价格趋势修复", weak_breadth: "市场广度低迷",
  breadth_not_improving: "市场广度尚未改善", repair_absent: "尚无可信修复",
};

export function MarketRegimeV5Panel({ data, tradeDate, status, token, owner }: {
  data: Regime; tradeDate?: string | null; status?: OpenApiSchemas["MarketEnvironmentRead"]["status"];
  token?: string | null; owner?: string;
}) {
  const id = useId();
  const [sector, setSector] = useState("");
  const sectorGroups = [{ title: "申万行业", items: data.sectors, key: "industry" },
    { title: "主题", items: data.themes ?? [], key: "theme" }];
  const selected = sectorGroups.flatMap((group) => group.items.map((item) => ({ item, key: `${group.key}:${item.symbol}` })))
    .find((row) => row.key === sector)?.item;
  const m = data.measurements;
  const r = data.rotation;
  return <Card id="v5-market-regime" className="scroll-mt-24">
    <CardHeader>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <CardTitle asChild><h2>V5.0 市场环境</h2></CardTitle>
        <Button asChild variant="outline" size="sm"><Link href="/quant/routing">查看策略适配矩阵</Link></Button>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <details className="border-t border-border pt-2">
          <summary className="cursor-pointer text-sm font-medium">查看当前状态判定</summary>
          <p className="mt-2 text-sm text-muted-foreground">{data.version} · 普涨退出广度 {format(data.broad_exit_breadth20)}</p>
          {data.checks[data.proposed] ? <dl className="mt-2 flex flex-col gap-1 text-sm">
            {Object.entries(data.checks[data.proposed]).map(([key, passed]) => <div key={key} className="flex justify-between gap-2">
              <dt>{ruleNames[key] ?? key}</dt><dd>{passed == null ? "待齐" : passed ? "满足" : "未满足"}</dd>
            </div>)}
          </dl> : null}
        </details>
        <details className="border-t border-border pt-2">
          <summary className="cursor-pointer text-sm font-medium">查看行业轮动四象限</summary>
          <Table aria-label="行业分化与留存四象限" className="mt-2">
            <TableHeader><TableRow><TableHead scope="col">行业分化</TableHead><TableHead scope="col">高留存</TableHead><TableHead scope="col">低留存</TableHead></TableRow></TableHeader>
            <TableBody>
              <TableRow><TableHead scope="row">高</TableHead><QuadrantCell value="wide_persistent" active={r.quadrant} /><QuadrantCell value="wide_fast" active={r.quadrant} /></TableRow>
              <TableRow><TableHead scope="row">低</TableHead><QuadrantCell value="narrow_persistent" active={r.quadrant} /><QuadrantCell value="narrow_fast" active={r.quadrant} /></TableRow>
            </TableBody>
          </Table>
          <p className="mt-2 text-sm text-muted-foreground">高分化与高留存的基线分别为 {format(data.thresholds.industry_dispersion)} 和 {format(data.thresholds.strong_persistence)}。</p>
        </details>
      </div>
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge variant={data.market === "M6" ? "destructive" : "default"}>{data.market} · {marketV5Names[data.market]}</Badge>
        <span>{transitionNames[data.transition]}</span>
        {data.transition === "confirming" ? <span>{data.proposed} · {data.candidate_days}/{data.confirmation_days} 个交易日</span> : null}
        {tradeDate ? <span className="text-muted-foreground">{tradeDate} 收盘</span> : null}
        {status === "loading" || status === "incomplete" ? <span className="text-muted-foreground">
          {status === "loading" ? "收盘快照待更新" : "收盘证据待齐"}
        </span> : null}
      </div>
      {data.labels.some((label) => label !== data.market) ? <div className="flex flex-wrap gap-2">
        {data.labels.filter((label) => label !== data.market).map((label) => <Badge key={label} variant="outline">{label} · {marketV5Names[label]}</Badge>)}
      </div> : null}
      <div className="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-3">
        <Measurements title="方向与趋势质量" items={[
          ["Slope20 / Slope60", `${format(m.log_slope20)} / ${format(m.log_slope60)}`],
          ["日趋势变化率 20 / 60", `${format(m.trend_rate20)} / ${format(m.trend_rate60)}`],
          ["趋势拟合优度 R²", format(m.r2_20, decimal)],
        ]} />
        <Measurements title="广度" items={[
          ...[5, 20, 60, 120].map((n): [string, string] => {
            const sample = m.breadth[String(n)];
            return [`MA${n} 上方`, sample ? `${format(sample.ratio)} · ${sample.eligible} 只` : "待齐"];
          }),
          ["MA20 广度五日变化", format(m.breadth_change5)],
          ["上涨比例 / 个股收益中位数", `${format(m.advance_ratio)} / ${format(m.median_return)}`],
        ]} />
        <Measurements title="行业分化与持续性" items={[
          ["行业收益离散度", format(r.dispersion20)], ["行业正收益比例", format(r.positive_ratio)],
          [`前 ${r.top_k} 行业五日留存`, format(r.top_k_retention)], ["排名 Spearman 相关", format(r.rank_spearman, decimal)],
          ["轮动研究象限", r.quadrant ? quadrants[r.quadrant] : "待齐"],
        ]} />
        <Measurements title="系统风险与修复" items={[
          ["60 日回撤 / 严重度分位", `${format(m.drawdown60)} / ${format(m.drawdown_percentile)}`],
          ["20 日新低比例 / 五日变化", `${format(m.new_low_ratio20)} / ${format(m.new_low_change5)}`],
          ["上涨／下跌证券成交量比", format(m.up_down_volume_ratio, decimal)],
          ["跌停比例 / 波动历史分位", `${format(m.limit_down_ratio)} / ${format(m.volatility_percentile)}`],
        ]} />
        <Measurements title="中证全指收益构成" items={[
          ["隔夜对数收益", format(m.benchmark_overnight_return)], ["日内对数收益", format(m.benchmark_intraday_return)],
        ]} />
      </div>
      <div className="grid min-w-0 gap-4 md:grid-cols-2">
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor={`${id}-sector`}>行业与主题状态</FieldLabel>
            <Select value={selected ? sector : ""} onValueChange={setSector} disabled={!sectorGroups.some((group) => group.items.length)}>
              <SelectTrigger id={`${id}-sector`} className="w-full"><SelectValue placeholder="选择行业或主题" /></SelectTrigger>
              <SelectContent>{sectorGroups.map((group) => <SelectGroup key={group.key}>{group.items.map((item) => (
                <SelectItem key={item.symbol} value={`${group.key}:${item.symbol}`}>{group.title} · {item.name}</SelectItem>
              ))}</SelectGroup>)}</SelectContent>
            </Select>
          </Field>
          {selected ? <ScopeState state={selected} sector /> : null}
        </FieldGroup>
        {token ? <LocalRegime token={token} owner={owner} tradeDate={tradeDate} /> : null}
      </div>
    </CardContent>
  </Card>;
}

function QuadrantCell({ value, active }: { value: keyof typeof quadrants; active: Regime["rotation"]["quadrant"] }) {
  return <TableCell>{value === active ? <Badge>{quadrants[value]} · 当前</Badge> : quadrants[value]}</TableCell>;
}

function Measurements({ title, items }: { title: string; items: [string, string][] }) {
  return <section className="min-w-0 border-t border-border pt-2">
    <h3 className="text-sm font-medium">{title}</h3>
    <dl className="mt-2 flex flex-col gap-1.5 text-sm">{items.map(([label, value]) => <div key={label} className="flex flex-wrap justify-between gap-x-2">
      <dt className="text-muted-foreground">{label}</dt><dd className="tabular-nums">{value}</dd>
    </div>)}</dl>
  </section>;
}

function ScopeState({ state, sector = false }: { state: Scope; sector?: boolean }) {
  const localNames = { M2: "局部上行", M4: "局部修复", M5: "局部下行" };
  return <div className="flex flex-col gap-2 text-sm" aria-live="polite">
    {!sector ? <p className="font-medium">{state.symbol}</p> : null}
    <div className="flex flex-wrap gap-2">{state.labels.map((label) => <Badge key={label} variant="outline">
      {label} · {(label === "M2" || label === "M4" || label === "M5") ? localNames[label] : marketV5Names[label]}
    </Badge>)}</div>
    <p className="tabular-nums">20 日绝对收益 {format(state.absolute_return20)} · 日趋势变化率 {format(state.trend_rate20)}</p>
    {sector ? <p className="tabular-nums">相对中证全指对数收益 {format(state.relative_log_return20)}</p> : null}
  </div>;
}

function LocalRegime({ token, owner, tradeDate }: { token: string; owner?: string; tradeDate?: string | null }) {
  const id = useId();
  const [draft, setDraft] = useState("");
  const [symbol, setSymbol] = useState("");
  const input = draft.trim().toUpperCase();
  const valid = /^\d{6}\.(SH|SZ|BJ)$/.test(input);
  const query = useQuery({
    queryKey: ["market-local-regime", owner, tradeDate, symbol],
    queryFn: ({ signal }) => readLocalMarketRegime(token, symbol, signal),
    enabled: Boolean(tradeDate && symbol), retry: false,
  });
  return <div className="min-w-0">
    <form onSubmit={(event) => { event.preventDefault(); if (valid) setSymbol(input); }}>
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor={id}>证券局部状态</FieldLabel>
          <div className="flex gap-2">
            <Input id={id} value={draft} onChange={(event) => setDraft(event.target.value)} maxLength={9}
              placeholder="600000.SH" aria-describedby={`${id}-help`} />
            <Button type="submit" variant="outline" disabled={!valid || !tradeDate || query.isFetching}>查看</Button>
          </div>
          <FieldDescription id={`${id}-help`}>输入带交易所后缀的 A 股代码。</FieldDescription>
        </Field>
      </FieldGroup>
    </form>
    {symbol ? <div className="mt-2">
      {query.isPending ? <LoadingState>正在读取 {symbol} 的收盘数据</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data?.state ? <ScopeState state={query.data.state} /> : null}
      {query.data && !query.data.state ? <EmptyState title="缺少该证券的收盘样本">请核对代码或等待行情补齐。</EmptyState> : null}
    </div> : null}
  </div>;
}
