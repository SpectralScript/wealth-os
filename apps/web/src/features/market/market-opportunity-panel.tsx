"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketStrategyNames, readMarketOpportunitySimulation, type MarketSimulation } from "./market-monitor-client";

import { MarketEnvironmentExamples } from "./market-environment-examples";

const MarketEnvironmentPrinciples = dynamic(
  () => import("./market-environment-principles").then(module => module.MarketEnvironmentPrinciples),
  { loading: () => <LoadingState>正在打开市场环境原理…</LoadingState> },
);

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
const options = {
  market: {
    M1: "M1 普涨牛市", M2: "M2 结构性牛市", M3: "M3 震荡市场", M4: "M4 下跌后的反弹",
    M5: "M5 持续下跌", M0: "M0 未知或混合",
  },
  sentiment: { ice: "冰点", repair: "修复", ferment: "发酵", climax: "高潮", retreat: "退潮" },
  risk: { normal: "正常", high: "偏高", extreme: "极高" },
  event: { preset: "场景预设", missing: "缺少证据", weak: "偏弱", neutral: "中性", strong: "显著正向" },
} satisfies { [Key in keyof MarketSimulation]: Record<MarketSimulation[Key], string> };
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
        <Tabs defaultValue="close" className="min-w-0">
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-3 px-4 py-3">
            <CardTitle asChild className="text-base"><h2 id="market-opportunity-title" className="scroll-mt-24">策略机会与路由</h2></CardTitle>
            <TabsList aria-label="机会评分模式" className="h-auto flex-wrap justify-start">
              <TabsTrigger value="close">收盘评估</TabsTrigger>
              <TabsTrigger value="simulation">路由模拟</TabsTrigger>
              <TabsTrigger value="examples">典型实例</TabsTrigger>
              <TabsTrigger value="principles">识别原理</TabsTrigger>
            </TabsList>
          </CardHeader>
          <CardContent className="min-w-0 px-4 pb-4 pt-0">
            <TabsContent value="close" className="mt-0 min-w-0">
              {data && !error ? <OpportunityResults report={data} date={tradeDate} /> :
                pending ? <div role="status"><LoadingState>正在读取收盘机会评估…</LoadingState></div> :
                  <EmptyState title="暂无可用的收盘机会评估"
                    action={<Button variant="outline" size="sm" onClick={retry}>重新读取</Button>} />}
            </TabsContent>
            <TabsContent value="simulation" className="mt-0 min-w-0">
              <OpportunitySimulator />
            </TabsContent>
            <TabsContent value="examples" className="mt-0 min-w-0">
              <MarketEnvironmentExamples />
            </TabsContent>
            <TabsContent value="principles" className="mt-0 min-w-0">
              <MarketEnvironmentPrinciples />
            </TabsContent>
          </CardContent>
        </Tabs>
      </Card>
    </section>
  );
}

function OpportunitySimulator() {
  const id = useId();
  const { accessToken, user } = useSession();
  const [scenario, setScenario] = useState<MarketSimulation>({
    market: "M2", sentiment: "ferment", risk: "normal", event: "preset",
  });
  const query = useQuery({
    queryKey: ["market-opportunity-simulation", user?.id, scenario],
    queryFn: ({ signal }) => readMarketOpportunitySimulation(accessToken!, scenario, signal),
    enabled: !!accessToken, retry: false, staleTime: 60_000,
  });
  const update = <Key extends keyof MarketSimulation>(key: Key, value: MarketSimulation[Key]) => {
    setScenario((current) => ({ ...current, [key]: value }));
  };
  return <div className="grid min-w-0 gap-3">
    <FieldGroup className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <ScenarioSelect id={`${id}-market`} label="市场环境" values={options.market}
        selected={scenario.market} change={(value) => update("market", value)} />
      <ScenarioSelect id={`${id}-sentiment`} label="短线情绪" values={options.sentiment}
        selected={scenario.sentiment} change={(value) => update("sentiment", value)} />
      <ScenarioSelect id={`${id}-risk`} label="市场风险" values={options.risk}
        selected={scenario.risk} change={(value) => update("risk", value)} />
      <ScenarioSelect id={`${id}-event`} label="事件预期差" values={options.event}
        selected={scenario.event} change={(value) => update("event", value)} />
    </FieldGroup>
    <p className="text-xs text-muted-foreground">使用合成数据演示研究路由。策略表现仍待验证。</p>
    {query.data ? <OpportunityResults report={query.data} /> :
      query.isPending ? <div role="status"><LoadingState>正在计算模拟结果…</LoadingState></div> :
        <EmptyState title="暂时无法计算模拟结果"
          action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />}
  </div>;
}

function ScenarioSelect<Value extends string>({ id, label, values, selected, change }: {
  id: string; label: string; values: Record<Value, string>; selected: Value; change: (value: Value) => void;
}) {
  return <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={selected} onValueChange={(value) => change(value as Value)}>
      <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
      <SelectContent><SelectGroup>
        {Object.entries(values).map(([key, name]) => <SelectItem key={key} value={key}>{String(name)}</SelectItem>)}
      </SelectGroup></SelectContent>
    </Select>
  </Field>;
}

export function OpportunityResults({ report, date }: { report: Report; date?: string | null }) {
  return <div className="grid min-w-0 gap-2">
    <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
      <p className="text-sm font-semibold" role="status">{summaryNames[report.summary]}</p>
      {date ? <span className="text-xs text-muted-foreground">{date} 收盘</span> : null}
    </div>
    <Table aria-label={report.source === "simulation" ? "模拟策略路由结果" : "收盘策略机会评分"}>
      <TableHeader>
        <TableRow className="bg-muted/30">
          <TableHead>策略</TableHead>
          <TableHead className="whitespace-nowrap text-right">匹配度 / 100</TableHead>
          <TableHead className="whitespace-nowrap text-right">证据覆盖</TableHead>
          <TableHead className="whitespace-nowrap">研究路由</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {report.rows.map((row) => {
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
      </TableBody>
    </Table>
    {report.source === "close" && report.metrics.event_surprise == null ? <p className="text-xs text-muted-foreground">
      当前收盘快照缺少事件预期差，可到 <Link href="/research/hypotheses" className="underline underline-offset-2">研究假设</Link> 核对事件证据。
    </p> : null}
  </div>;
}
