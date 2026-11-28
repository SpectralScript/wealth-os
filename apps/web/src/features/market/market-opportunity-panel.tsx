"use client";

import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { TableCell, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketStrategyNames } from "./market-monitor-client";

type Report = OpenApiSchemas["MarketOpportunitiesRead"];
type Match = OpenApiSchemas["StrategyOpportunityRead"];
type Factor = OpenApiSchemas["OpportunityFactorRead"]["factor"];

const factorNames: Record<Factor, string> = {
  medium_trend: "中期上涨趋势", momentum: "短期正动量", quality: "趋势质量", breadth: "市场广度水平",
  breadth_repair: "市场广度修复", sector_persistence: "板块持续性", acceleration: "趋势加速度",
  short_profit: "短线赚钱效应", event_surprise: "事件预期差",
};
const statusNames = {
  priority: { name: "优先研究", variant: "default" }, watch: { name: "谨慎观察", variant: "secondary" },
  inactive: { name: "暂不启动", variant: "outline" }, pending: { name: "等待确认", variant: "outline" },
  veto: { name: "风险否决", variant: "destructive" },
} as const;
const reasonNames: Record<Match["reason"], string> = {
  qualified: "机会、核心证据与当前路由均满足", score: "匹配度未达到优先研究门槛",
  weak_core: "核心因子偏弱", missing_evidence: "所需证据不足", market: "当前市场状态未开放此策略",
  risk: "独立风险否决", risk_review: "先复核市场风险", risk_unknown: "风险证据待齐", confirmation: "等待市场状态或快照确认",
};
const summaryNames: Record<Report["summary"], string> = {
  priorities: "存在优先研究方向", observe: "以观察为主", inactive: "当前无优先研究方向",
  pending: "等待研究证据", veto: "独立风险否决，暂停研究路由",
};
const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 0 });
const scoreNumber = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 1 });
const weights: Record<number, string> = { 3: "核心", 2: "重要", 1: "辅助" };

export function MarketOpportunityPanel({ data, tradeDate, pending, error, retry }: {
  data?: Report | null;
  tradeDate?: string | null;
  pending: boolean;
  error: boolean;
  retry: () => void;
}) {
  return (
    <section aria-labelledby="market-opportunity-title" className="min-w-0">
      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-3 px-4 py-3">
          <CardTitle asChild className="text-base"><h2 id="market-opportunity-title" className="scroll-mt-24">策略机会与路由</h2></CardTitle>
          <Button asChild variant="outline" size="sm"><Link href="/market/validation" prefetch={false}>研究验证</Link></Button>
        </CardHeader>
        <CardContent className="min-w-0 px-4 pb-4 pt-0">
          {data && !error ? <OpportunityResults report={data} date={tradeDate} /> :
            pending ? <div role="status"><LoadingState>正在读取收盘机会评估…</LoadingState></div> :
              <EmptyState title="暂无可用的收盘机会评估"
                action={<Button variant="outline" size="sm" onClick={retry}>重新读取</Button>} />}
        </CardContent>
      </Card>
    </section>
  );
}

export function OpportunityResults({ report, date }: { report: Report; date?: string | null }) {
  return <div className="grid min-w-0 gap-2">
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <p className="text-sm font-semibold" role="status">{summaryNames[report.summary]}</p>
      {date ? <span className="text-xs text-muted-foreground">{date} 收盘</span> : null}
    </div>
    <DataTable aria-label={report.source === "simulation" ? "模拟策略路由结果" : "收盘策略机会评分"} rows={report.rows} headerRowClassName="bg-muted/30"
      columns={[
        { label: "策略", value: r => r.strategy },
        { label: "匹配度 / 100", value: r => r.score, className: "whitespace-nowrap text-right" },
        { label: "证据覆盖", value: r => r.coverage, className: "whitespace-nowrap text-right" },
        { label: "研究路由", value: r => statusNames[r.status].name, className: "whitespace-nowrap" },
      ]}>
      {(shown) => shown.map((row) => {
            const status = statusNames[row.status];
            const reason = row.reason === "missing_evidence" && row.missing_core.length
              ? `缺少${row.missing_core.map((factor) => factorNames[factor]).join("、")}`
              : reasonNames[row.reason];
            return <TableRow key={row.strategy}>
              <TableCell className="min-w-40">
                <strong className="text-sm">{row.strategy} {marketStrategyNames[row.strategy]}</strong>
                <details className="mt-1 text-xs">
                  <summary className="cursor-pointer text-muted-foreground" aria-label={`查看 ${row.strategy} 策略评分依据`}>评分依据</summary>
                  <dl className="mt-2 grid min-w-48 gap-1">
                    {row.factors.map((entry) => <div key={entry.factor} className="flex justify-between gap-2">
                      <dt className="text-muted-foreground">{factorNames[entry.factor]} · {weights[entry.weight]}</dt>
                      <dd className="tabular-nums">{entry.value == null ? "待核验" : percentage.format(entry.value)}</dd>
                    </div>)}
                  </dl>
                </details>
              </TableCell>
              <TableCell className="whitespace-nowrap text-right tabular-nums">
                <strong>{row.score === null ? "—" : scoreNumber.format(row.score)}</strong>
                <span className="block text-xs text-muted-foreground">门槛 {row.threshold}</span>
              </TableCell>
              <TableCell className="text-right tabular-nums">{percentage.format(row.coverage)}</TableCell>
              <TableCell>
                <Badge variant={status.variant} className="whitespace-nowrap">{status.name}</Badge>
                <p className="mt-1 min-w-24 text-xs text-muted-foreground">{reason}</p>
              </TableCell>
            </TableRow>;
          })}
    </DataTable>
    {report.source === "close" && report.metrics.event_surprise == null ? <p className="text-xs text-muted-foreground">
      当前收盘快照缺少事件预期差，可到 <Link href="/research/hypotheses" className="underline underline-offset-2">研究假设</Link> 核对事件证据。
    </p> : null}
  </div>;
}
