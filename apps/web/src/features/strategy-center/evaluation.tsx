import { instrumentLink } from "@/features/market/instrument-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useState } from "react";
import { SelectField } from "@/components/ui/select-field";
import { ReturnCalendar } from "@/features/metrics/return-calendar";
import { DivergingValue } from "@/features/metrics/diverging-value";
import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import { money } from "@/features/resonance/model";
import type { Detail, Summary } from "./model";
import { SummaryTable } from "@/components/ui/summary-table";
import { Go } from "./shared";

export function Diagnostics({ summary, capital }: { summary: Summary; capital: number }) {
  const [view, setView] = useState("nav");
  const a = summary.analysis;
  const days = summary.daily;
  if (!a || !days?.length) return null;
  const start = days[0].day,
    end = days.at(-1)!.day;
  const riskLimit = Object.values(a.risk).reduce<number>((peak, value) =>
    value != null && Number.isFinite(value) ? Math.max(peak, Math.abs(value)) : peak, 0);
  const hasDrawdown = days.some((day) => Number.isFinite(day.drawdown));
  const labels: Record<string, string> = {
    nav: hasDrawdown ? "累计净值与回撤" : "累计净值",
    drawdown: "回撤",
    rolling: "滚动 20 日收益",
    overlap: "重叠市值占比",
    monthly: "月度收益",
    pairs: "成员相关性",
    risk: "风险贡献",
  };
  const points: [string, number | null][] = days.map((d) => [
    d.day,
    view === "nav"
      ? capital > 0 ? d.equity / capital : null
      : view === "drawdown"
        ? (d.drawdown ?? null)
        : view === "rolling"
          ? (d.rolling ?? null)
          : (d.risk?.overlap_ratio ?? null),
  ]);
  return (
    <ContentLayout layout="grid" spacing="compact">
      <SelectField
        label={summary.label + " · " + start + " 至 " + end}
        options={labels}
        value={view}
        onChange={setView}
      />
      {view === "monthly" ? (
        <ReturnCalendar returns={new Map(Object.entries(a.monthly))} />
      ) : view === "pairs" ? (
        <SummaryTable
          title="相关性"
          headers={["成员", "日收益相关", "回撤相关"]}
          numeric={[1, 2]}
          rows={a.pairs.map((p) => [
            <span key="members" className="whitespace-nowrap">{p.a} / {p.b}</span>,
            <DivergingValue key="returns" value={p.returns} limit={1} />,
            <DivergingValue key="drawdowns" value={p.drawdowns} limit={1} />,
          ])}
        />
      ) : view === "risk" ? (
        <>
          <p>按成员每日损益与组合收益的协方差分配组合方差，零波动时留空。</p>
          <SummaryTable
            title="方差贡献"
            headers={["成员", "贡献比例"]}
            numeric={[1]}
            rows={Object.entries(a.risk).map(([code, v]) => [
              code, <DivergingValue key={code} value={v} limit={riskLimit} percent />,
            ])}
          />
        </>
      ) : points.some(([, v]) => v != null) && days.length > 1 ? (
        <MetricSeriesChart
          key={view + start + end}
          fullRange
          tradingSessions
          reference={view === "nav" ? undefined : { value: 0 }}
          label={labels[view]}
          range={{ start, end }}
          plots={[
            {
              id: view,
              name: view === "nav" ? "累计净值" : labels[view],
              unit: view === "nav" ? "number" : "percent",
              unitLabel: view === "nav" ? "净值" : "%",
              chart: view === "drawdown" ? "area" : "line", underwater: view === "drawdown",
              color: view === "drawdown" ? "--danger" : "--primary",
              points,
            },
            ...(view === "nav" && hasDrawdown ? [{
              id: "underwater", name: "水下回撤", unit: "percent" as const, chart: "area" as const,
              color: "--danger", unitLabel: "回撤",
              underwater: true,
              points: days.map((day): [string, number | null] => [day.day, day.drawdown ?? null]),
            }] : []),
          ]}
        />
      ) : (
        <p>当前区间缺少可比较数据。</p>
      )}
      <p className="text-sm text-muted-foreground">
        收盘超限 {summary.breach_days} 日。重叠市值按同一证券扣除最大成员持仓后的余额计算。
      </p>
    </ContentLayout>
  );
}

export function Shadow({ detail }: { detail: Detail }) {
  const pilot = detail.forward?.pilot;
  if (!pilot?.samples?.length) return null;
  return (
    <ContentLayout layout="grid" spacing="compact">
      <p>
        影子对照 · 未决 {pilot.pending} 笔 · 拒绝后盈利 {pilot.missed} 笔 · 拒绝后亏损 {pilot.avoided} 笔
      </p>
      <p className="text-sm text-muted-foreground">
        仅对原 N4 模拟成交分组，未平仓不计损益。SC-02
        以当日开放研究机会为准，缺少周线快照时留空。分组损益不代表独立组合回报。
      </p>
      <SummaryTable
        title="条件对照"
        headers={["条件", "已知", "符合", "已平仓", "符合但未结算", "模拟损益（元）"]}
        numeric={[1, 2, 3, 4, 5]}
        rows={Object.entries(pilot.groups).map(([k, g]) => [
          k === "周线回踩" ? "周线稳涨回踩" : k,
          g.known,
          g.selected,
          g.closed,
          g.selected - g.closed,
          g.closed ? money(g.profit) : "—",
        ])}
      />
      <SummaryTable
        title="人工复核结果"
        headers={["计划日", "证券", "周线稳涨回踩", "SC-02", "判断", "模拟损益（元）"]}
        numeric={[5]}
        rows={pilot.samples.map((s) => [
          s.due,
          instrumentLink(s.symbol),
          s.weekly == null ? "—" : s.weekly ? "入选" : "未入选",
          s.research == null ? "—" : s.research ? "有" : "无",
          s.choice === "accept"
            ? "采纳"
            : s.choice === "decline"
              ? "拒绝"
              : s.choice === "defer"
                ? "延后"
                : "未处理",
          s.profit == null ? null : money(s.profit),
        ])}
      />
      <Go href="/reviews/decisions">核对实际结果</Go>
    </ContentLayout>
  );
}
