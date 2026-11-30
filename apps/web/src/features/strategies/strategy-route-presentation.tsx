"use client";

import { Activity, ArrowUpRight, ClipboardCheck, Eye, ShieldAlert } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { marketRegimeDetailHref, marketV5Label } from "@/features/market/market-mechanisms";
import type { StrategyResearchRoute } from "@/lib/api/strategy-versions";
import { cn } from "@/lib/utils";

import { familyShortLabels } from "./strategy-evidence-labels";

type Version = StrategyResearchRoute["versions"][number];
type MarketFitRow = NonNullable<StrategyResearchRoute["matrix"]>[number];
type Fit = MarketFitRow["permissions"][keyof MarketFitRow["permissions"]];
type MarketRisk = NonNullable<StrategyResearchRoute["market_risk"]>;

export const routeReasons = {
  market_data: "市场数据待齐", market_confirmation: "市场状态待确认", market_risk: "市场风控暂停研究路由",
  market_mismatch: "当前市场超出适用范围", version_unavailable: "策略版本或策略包不可用",
  matrix_pause: "当前市场环境下暂停新增机会", matrix_observe: "当前市场环境下仅观察",
  evidence_pending: "策略资格待复核", missing_sample: "需明确两个验证阶段的归档回测",
  product_scope: "待补对应 ETF 的可验真归档回测",
  different_inputs: "两阶段的证券、参数、起始资金或基准口径有差异",
  health_evidence_pending: "待补同环境历史分布，可纸面跟踪",
  nonpositive_sample: "至少一个阶段的日均净收益未超过零", research_review: "可进入人工研究复核",
} satisfies Record<Version["reason"], string>;

const risks = {
  low: ["低", "ok"], normal: ["正常", "ok"], high: ["高", "failed"], veto: ["否决", "failed"], unknown: ["待核验", "neutral"],
} as const satisfies Record<MarketRisk, readonly [string, StatusTone]>;
const decisionSurfaces = {
  ok: "bg-success/[0.06]", degraded: "bg-warning/[0.07]", failed: "bg-danger/[0.07]", neutral: "bg-muted/35",
} satisfies Record<StatusTone, string>;
const decisionIcons = { ok: ClipboardCheck, degraded: Eye, failed: ShieldAlert, neutral: Eye };
export const marketFit = {
  priority: { label: "优先研究", tone: "ok", surface: "border-l-success/65 bg-success/[0.07]" },
  observe: { label: "条件观察", tone: "degraded", surface: "border-l-warning/65 bg-warning/[0.07]" },
  pause: { label: "暂停新增", tone: "failed", surface: "border-l-danger/65 bg-danger/[0.065]" },
} as const satisfies Record<Fit, { label: string; tone: StatusTone; surface: string }>;
const matrixColumns = ["fundamental_revaluation", "sector_etf_rotation", "leadership_momentum", "market_rebound", "stock_reversal", "sentiment_events"] as const;
const fitOrder = ["priority", "observe", "pause"] as const;
const noComparison = "none";
export const strategyFitMatrixHref = "/quant/routing#strategy-fit-matrix";
const holdingsNote = "已有模拟头寸继续按原策略与风险流程管理。";

export function routeVersionTone(item: Version): StatusTone {
  if (item.reason === "research_review") return "ok";
  if (Object.values(item.gates ?? {}).includes("blocked")
    || ["market_risk", "market_mismatch", "matrix_pause", "version_unavailable"].includes(item.reason)) return "failed";
  return "degraded";
}

function routeDecision(data: StrategyResearchRoute) {
  const candidates = data.versions.filter((item) => item.reason === "research_review").length;
  const riskPaused = data.market_blocker === "market_risk" || data.market === "M6";
  const tone: StatusTone = riskPaused ? "failed" : data.market_blocker ? "degraded" : data.mode === "research" ? "ok" : "neutral";
  const title = data.mode === "cash" ? "现金观察" : `${candidates} 个策略版本可进入研究复核`;
  const message = data.market_blocker ? `${routeReasons[data.market_blocker]}。` : data.mode === "cash"
    ? "当前条件下暂无符合复核条件的版本。"
    : "继续核对产业与事件证据、右侧确认、组合风险和可成交性，再由人工决定。";
  return { title, message, tone, riskPaused };
}

export function StrategyRouteStatus({ data, prominent = false }: { data: StrategyResearchRoute; prominent?: boolean }) {
  const { title, message, tone, riskPaused } = routeDecision(data);
  const labels = data.market_labels?.filter((label) => label !== data.market) ?? [];
  const [riskLabel, riskTone] = risks[data.market_risk ?? "unknown"];
  const DecisionIcon = decisionIcons[tone];

  if (!prominent) return <Alert variant={riskPaused ? "destructive" : "default"}>
    <AlertTitle>{title}</AlertTitle>
    <AlertDescription>
      <p>{message}</p>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {data.market_date ? <span>收盘日 {data.market_date}</span> : null}
        {data.market ? <span>{marketV5Label(data.market)}</span> : null}
        {labels.length ? <span>同日标签 {labels.map(marketV5Label).join("、")}</span> : null}
        {data.market_risk ? <span>市场风险 {riskLabel}</span> : null}
        <Link className="underline underline-offset-4" href={marketRegimeDetailHref}>查看市场依据</Link>
        <Link className="underline underline-offset-4" href="/portfolio/positions">查看真实持仓</Link>
      </div>
    </AlertDescription>
  </Alert>;

  const marketPending = data.market_blocker === "market_data" || data.market_blocker === "market_confirmation";
  return <Card asChild className="overflow-hidden">
    <section aria-label="市场状态与路由结论">
      <div className="grid min-w-0 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <div className={cn("grid min-w-0 content-start gap-3 px-4 py-5 sm:px-6 sm:py-6",
          riskPaused ? "bg-danger/[0.045]" : marketPending ? "bg-warning/[0.04]" : "bg-gradient-to-br from-primary/[0.10] to-card")}>
          <div className="flex min-w-0 items-center gap-2 text-sm font-medium text-muted-foreground">
            <Activity aria-hidden="true" className={cn("size-4 shrink-0", riskPaused ? "text-danger" : marketPending ? "text-warning" : "text-primary")} />
            {marketPending && data.market ? "最近识别的市场状态" : "当前市场状态"}
          </div>
          <h2 className="text-balance break-words text-2xl font-semibold leading-tight tracking-tight sm:text-3xl">{marketV5Label(data.market)}</h2>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <span className="text-sm tabular-nums text-muted-foreground">{data.market_date ? `收盘日 ${data.market_date}` : "收盘日待核对"}</span>
            <StatusPill tone={riskTone}>市场风险 {riskLabel}</StatusPill>
          </div>
          {labels.length ? <p className="text-xs leading-relaxed text-muted-foreground">同日标签 · {labels.map(marketV5Label).join("、")}</p> : null}
        </div>
        <div className={cn("grid min-w-0 content-start gap-2.5 border-t px-4 py-5 lg:border-l lg:border-t-0 sm:px-6 sm:py-6", decisionSurfaces[tone])}>
          <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
            <DecisionIcon aria-hidden="true" className={cn("size-4", tone === "failed" ? "text-danger" : tone === "ok" ? "text-success" : tone === "degraded" && "text-warning")} />
            实际路由
          </div>
          <h2 className={cn("text-balance text-xl font-semibold leading-snug tracking-tight sm:text-2xl", riskPaused && "text-danger")}>{title}</h2>
          <p className="max-w-prose text-sm leading-relaxed text-muted-foreground">{message}</p>
          {riskPaused ? <div><StatusPill tone="failed">暂停新增研究机会</StatusPill></div> : null}
        </div>
      </div>
      <CardFooter className="flex-wrap gap-1 border-t py-2.5 sm:px-5">
        <Button asChild variant="ghost" size="sm" className="text-primary"><Link href={marketRegimeDetailHref}>
          查看市场依据<ArrowUpRight aria-hidden="true" />
        </Link></Button>
        {data.matrix?.length ? <Button asChild variant="ghost" size="sm"><a href="#strategy-fit-matrix">查看适配矩阵</a></Button> : null}
        <Button asChild variant="ghost" size="sm"><Link href="/portfolio/positions">查看真实持仓</Link></Button>
      </CardFooter>
    </section>
  </Card>;
}

function FitBadge({ fit }: { fit: Fit | undefined }) {
  const result = fit ? marketFit[fit] : undefined;
  return <StatusPill tone={result?.tone ?? "neutral"}>{result?.label ?? "待核对"}</StatusPill>;
}

export function StrategyMarketFit({ row, definitions, boardLinks = false }: {
  row: MarketFitRow; definitions: StrategyResearchRoute["definitions"]; boardLinks?: boolean;
}) {
  const experimental = new Set(definitions.filter((entry) => entry.track === "experimental").map((entry) => entry.family));
  const missing = matrixColumns.filter((family) => !row.permissions[family]);
  return <div className="grid min-w-0 gap-2.5">
    <div className="grid min-w-0 gap-2.5 sm:grid-cols-3">
      {fitOrder.map((fit) => {
        const families = matrixColumns.filter((family) => row.permissions[family] === fit);
        return <Card key={fit} role="group" aria-label={marketFit[fit].label} variant="flat" density="compact"
          className={cn("min-w-0 gap-2 border-l-2 p-3", marketFit[fit].surface)}>
          <div className="flex flex-wrap items-center justify-between gap-1.5">
            <FitBadge fit={fit} />
            <span className="text-xs tabular-nums text-muted-foreground">{families.length} 类</span>
          </div>
          {families.length ? <ul className="grid gap-1.5 text-sm">
            {families.map((family) => <li key={family} className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
              {boardLinks && fit !== "pause" ? <Link className="group inline-flex min-w-0 items-center gap-1 font-medium underline-offset-4 hover:underline focus-visible:underline"
                href={`/quant/strategy-boards#${family}`}>
                {familyShortLabels[family]}<ArrowUpRight aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground group-hover:text-primary" />
              </Link> :
                <span className="font-medium">{familyShortLabels[family]}</span>}
              {experimental.has(family) ? <Badge variant="outline">实验策略</Badge> : null}
            </li>)}
          </ul> : <p className="text-xs text-muted-foreground">暂无</p>}
        </Card>;
      })}
    </div>
    {missing.length ? <p className="text-sm text-muted-foreground">适配待核对　{missing.map((family) => familyShortLabels[family]).join("、")}</p> : null}
  </div>;
}

export function CurrentStrategyMarketFit({ data, compact = false }: { data: StrategyResearchRoute; compact?: boolean }) {
  const row = data.matrix?.find((entry) => entry.market === data.market);
  const hardPause = row?.market === "M6";
  if (!row || (data.market_blocker && !hardPause)) return null;
  const Heading = compact ? "h3" : "h2";
  return <Card asChild variant={compact ? "flat" : undefined}>
    <section aria-label="当前市场适配">
      <CardHeader className="gap-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle asChild><Heading>当前市场适配</Heading></CardTitle>
          <Badge variant="outline">{marketV5Label(row.market)}</Badge>
        </div>
        <CardDescription>{hardPause ? holdingsNote : "研究优先级按全市场主状态展示。新增机会仍须核对局部行业、策略认证和风险，并由人工复核。"}</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-2.5">
        <StrategyMarketFit row={row} definitions={data.definitions} boardLinks />
        {compact ? <Link href={strategyFitMatrixHref} className="w-fit text-sm text-primary underline-offset-4 hover:underline">查看六种环境的适配矩阵</Link> : null}
      </CardContent>
    </section>
  </Card>;
}

export function StrategyFitMatrix({ data }: { data: StrategyResearchRoute }) {
  const id = useId();
  const [comparison, setComparison] = useState(noComparison);
  if (!data.matrix?.length) return null;
  const compared = data.matrix.find((row) => row.market === comparison);
  const currentLabel = data.market_blocker === "market_data" || data.market_blocker === "market_confirmation" ? "最近识别" : "当前状态";
  const riskPaused = data.market_blocker === "market_risk" || data.market === "M6";
  return <Card id="strategy-fit-matrix" className="scroll-mt-24">
    <CardHeader>
      <CardTitle asChild><h2>市场适配矩阵</h2></CardTitle>
      <CardDescription>矩阵用于比较初始研究优先级。「{familyShortLabels.stock_reversal}」与「{familyShortLabels.sentiment_events}」在完成独立认证前仅供实验研究。{holdingsNote}</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Field className="w-full sm:max-w-64">
          <FieldLabel htmlFor={id}>对照其他市场环境</FieldLabel>
          <Select value={compared?.market ?? noComparison} onValueChange={setComparison}>
            <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value={noComparison}>仅查看矩阵</SelectItem>
              {data.matrix.map((row) => <SelectItem key={row.market} value={row.market}>
                {marketV5Label(row.market)}
              </SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="适配状态图例">
          {fitOrder.map((fit) => <FitBadge key={fit} fit={fit} />)}
        </div>
      </div>
      {compared ? <div className="grid gap-2" role="region" aria-label="市场情景对照">
        <p className="text-sm font-medium">情景对照 · {marketV5Label(compared.market)}</p>
        <StrategyMarketFit row={compared} definitions={data.definitions} />
      </div> : null}
      <Table aria-label="市场环境与策略适配矩阵" scrollLabel="市场适配矩阵横向滚动区"
        containerClassName="rounded-md border" className="min-w-[48rem]">
        <TableHeader><TableRow>
          <TableHead scope="col" className="sticky left-0 z-[1] min-w-44 bg-muted">市场状态</TableHead>
          {matrixColumns.map((family) => <TableHead key={family} scope="col" className="text-center">{familyShortLabels[family]}</TableHead>)}
        </TableRow></TableHeader>
        <TableBody>{data.matrix.map((row) => {
          const active = data.market === row.market;
          return <TableRow key={row.market} data-state={active ? "selected" : undefined}>
            <TableHead scope="row" aria-current={active && currentLabel === "当前状态" ? "true" : undefined}
              className={cn("sticky left-0 z-[1] w-44 border-r bg-card text-foreground",
                active && (riskPaused ? "border-l-2 border-l-danger text-danger" : "border-l-2 border-l-primary text-primary"))}>
              <span className="block">{marketV5Label(row.market)}</span>
              {active ? <span className="mt-1 block text-[11px]">{currentLabel}{riskPaused && row.market !== "M6" ? " · 风控暂停新增" : ""}</span> : null}
              {compared?.market === row.market ? <span className="mt-1 block text-[11px] text-muted-foreground">对照情景</span> : null}
            </TableHead>
            {matrixColumns.map((family) => <TableCell key={family} className={cn("whitespace-nowrap px-2 text-center",
              row.permissions[family] && marketFit[row.permissions[family]].surface)}>
              <FitBadge fit={row.permissions[family]} />
            </TableCell>)}
          </TableRow>;
        })}</TableBody>
      </Table>
    </CardContent>
  </Card>;
}
