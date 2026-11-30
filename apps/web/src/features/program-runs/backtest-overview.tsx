"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useId, useState } from "react";

import { Fact } from "@/components/ui/fact-grid";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints, reportNumber } from "@/features/metrics/metric-history-data";
import { fetchBacktestOverview } from "@/lib/api/program-runs";
import type { BacktestOverviewRead } from "@/types/program-run";

const EquityChart = dynamic(
  () => import("./backtest-equity-chart").then((module) => module.BacktestEquityChart),
  { ssr: false, loading: () => <LoadingState>正在加载净值图…</LoadingState> },
);
const money = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });

export function BacktestOverview({
  token, owner, runId, available,
}: { token: string; owner: string; runId: string; available: boolean }) {
  const query = useQuery({
    queryKey: ["program-runs", owner, "backtest-overview", runId],
    queryFn: ({ signal }) => fetchBacktestOverview(token, runId, signal),
    enabled: available,
    retry: false,
    gcTime: 0,
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle>回测总览</CardTitle>
        <CardDescription>权益与绩效来自同一份 WealthQuant 原生回测制品。</CardDescription>
      </CardHeader>
      <CardContent>
        {!available ? <EmptyState title="尚无回测总览">模拟回测成功保存后可查看净值与绩效。</EmptyState>
          : query.isPending ? <LoadingState>正在验真并读取回测总览…</LoadingState>
          : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : <OverviewContent key={query.data.overview.result_hash} data={query.data} />}
      </CardContent>
    </Card>
  );
}

function OverviewContent({ data }: { data: BacktestOverviewRead }) {
  const { overview } = data;
  const { points, risk } = overview;
  const episode = risk?.drawdown_episode ?? null;
  const history: HistoryDataset = {
    name: "回测总览", description: "本次回测制品保存的逐日权益和净收益", frequency: "日线",
    points: metricPoints(points, (point) => point.trade_date, (point) => ({
      equity: reportNumber(point.total_equity), daily: reportNumber(point.return_rate),
    }), (point) => {
      if (point.trade_date === episode?.peak_date) return "最大回撤起点";
      if (point.trade_date === episode?.trough_date) return "最大回撤低点";
      if (point.trade_date === episode?.recovery_date) return "最大回撤恢复";
    }),
  };
  const view = (metric: HistoryMetric, value: string | number) =>
    <MetricHistoryButton subject={points.length ? history : undefined} metric={metric}>{value}</MetricHistoryButton>;
  const id = useId();
  const [start, setStart] = useState(points[0]?.trade_date ?? "");
  const [end, setEnd] = useState(points.at(-1)?.trade_date ?? "");
  const visible = points.filter(({ trade_date }) => start <= trade_date && trade_date <= end);
  const sliced = visible.length < points.length;
  return (
    <div className="flex min-w-0 flex-col gap-5">
      <section aria-label="全区间绩效" className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">全区间绩效</h3>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Fact label="累计收益">{view({ key: "equity", label: "累计收益对应的逐日权益", unit: "money", chart: "line" }, percent.format(Number(overview.total_return)))}</Fact>
          <Fact label="最大回撤">{view({ key: "equity", label: "回撤对应的逐日权益", unit: "money", chart: "line" }, percent.format(Number(overview.maximum_drawdown)))}</Fact>
          <Fact label="年化波动率">{risk ? view({ key: "daily", label: "计算波动率的逐日净收益", unit: "percent", chart: "bar" }, percent.format(Number(risk.annualized_volatility))) : "观测不足"}</Fact>
          <Fact label="基准">未绑定基准</Fact>
        </dl>
        {risk ? <p className="text-xs text-muted-foreground">
          {risk.observation_count} 个逐日观测 · 按每年 {risk.periods_per_year} 个会话年化样本波动率。
        </p> : <p className="text-xs text-muted-foreground">年化波动率至少需要两个逐日收益观测。</p>}
        {episode ? <p className="text-sm">
          最大回撤区间 {episode.peak_date ?? "初始资金"} 至 {episode.trough_date}。
          {episode.recovery_date ? `${episode.recovery_date} 恢复。` : "截至期末仍未恢复。"}
        </p> : null}
      </section>
      {overview.return_summary ? <section aria-label="样本收益" className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold">样本收益</h3>
        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Fact label="日均净收益">{view({ key: "daily", label: "逐日净收益", unit: "percent", chart: "bar" }, percent.format(Number(overview.return_summary.mean_net_return)))}</Fact>
          <Fact label="日均超额收益">{overview.return_summary.mean_excess_return == null
            ? "未绑定基准" : percent.format(Number(overview.return_summary.mean_excess_return))}</Fact>
          <Fact label="日均对数增长">{overview.return_summary.mean_log_growth == null
            ? "净值归零" : view({ key: "daily", label: "计算对数增长的逐日净收益", unit: "percent", chart: "bar" }, percent.format(Number(overview.return_summary.mean_log_growth)))}</Fact>
          <Fact label="观测会话">{overview.return_summary.observations}</Fact>
        </dl>
        <p className="text-xs text-muted-foreground">按完整回测区间的交易日计算，净收益包含该回测采用的交易成本。</p>
      </section> : null}
      {points.length ? (
        <section aria-label="权益与逐日收益" className="flex min-w-0 flex-col gap-3">
          <h3 className="text-sm font-semibold">每日收盘权益（{overview.currency}）</h3>
          <EquityChart points={points} episode={episode} />
          <FieldGroup className="grid grid-cols-2 gap-3 lg:w-fit lg:grid-cols-[10rem_10rem_auto] lg:items-end">
            <Field>
              <FieldLabel htmlFor={`${id}-start`}>起始会话</FieldLabel>
              <Select value={start} onValueChange={setStart} disabled={points.length < 2}>
                <SelectTrigger id={`${id}-start`}><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  {points.filter((point) => point.trade_date <= end).map(({ trade_date }) =>
                    <SelectItem key={trade_date} value={trade_date}>{trade_date}</SelectItem>)}
                </SelectGroup></SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor={`${id}-end`}>结束会话</FieldLabel>
              <Select value={end} onValueChange={setEnd} disabled={points.length < 2}>
                <SelectTrigger id={`${id}-end`}><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  {points.filter((point) => start <= point.trade_date).map(({ trade_date }) =>
                    <SelectItem key={trade_date} value={trade_date}>{trade_date}</SelectItem>)}
                </SelectGroup></SelectContent>
              </Select>
            </Field>
            <Button type="button" variant="outline" disabled={!sliced} className="col-span-2 w-fit lg:col-span-1" onClick={() => {
              setStart(points[0].trade_date);
              setEnd(points[points.length - 1].trade_date);
            }}>恢复全区间</Button>
          </FieldGroup>
          <p role="status" className="text-xs text-muted-foreground">
            显示 {visible.length} / {points.length} 个原始会话。日期筛选仅用于下方明细。
          </p>
          <Table aria-label="逐日权益与收益" className="text-xs [&_td]:px-2 [&_th]:px-2 sm:text-sm sm:[&_td]:px-4 sm:[&_th]:px-4">
            <TableHeader><TableRow>
              <TableHead>会话</TableHead><TableHead>收盘权益（元）</TableHead><TableHead>日收益</TableHead>
            </TableRow></TableHeader>
            <TableBody>{visible.map((point) => (
              <TableRow key={point.trade_date}>
                <TableCell className="whitespace-nowrap">{point.trade_date}</TableCell>
                <TableCell className="tabular-nums">{money.format(Number(point.total_equity))}</TableCell>
                <TableCell className="tabular-nums">{percent.format(Number(point.return_rate))}</TableCell>
              </TableRow>
            ))}</TableBody>
          </Table>
        </section>
      ) : <EmptyState title="没有已保存的权益观测">当前结果没有可展示的逐日权益。</EmptyState>}
      <details className="min-w-0 text-sm">
        <summary className="w-fit cursor-pointer rounded-sm focus-visible:outline-2">查看指标来源</summary>
        <dl className="mt-3 grid gap-3 sm:grid-cols-2">
          <Fact label="原始结果校验值">{data.artifact_hash}</Fact>
          <Fact label="回测结果摘要">{overview.result_hash}</Fact>
          <Fact label="原生绩效摘要">{overview.performance_hash}</Fact>
          {risk ? <Fact label="公开指标报告摘要">{risk.report_hash}</Fact> : null}
        </dl>
      </details>
    </div>
  );
}
