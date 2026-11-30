"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { readMarketRecoveryEvents } from "@/features/market/market-monitor-client";
import { formatHistoryValue, type MetricPlotSeries } from "@/features/metrics/metric-series";
import { recoveryPhaseLabel, recoveryTransitionReasons, type RecoveryTimelinePhase } from "@/features/research/recovery-labels";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { BoardAccess } from "./strategy-board-watch";

const ComparisonChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((mod) => mod.MetricSeriesChart), {
  ssr: false,
  loading: () => <LoadingState>正在绘制宽基走势</LoadingState>,
});
const phaseTone: Record<RecoveryTimelinePhase, StatusTone> = {
  PH0: "degraded", PH1: "degraded", PH2: "ok", PH3: "ok", FAIL: "failed", END: "neutral",
};
const indexColors: Readonly<Record<string, string>> = {
  "000985.CSI": "--primary", "000300.SH": "--chart-2", "000905.SH": "--chart-3", "000852.SH": "--chart-4",
};
const gateLabels = {
  drawdown: "超跌条件", exhaustion: "事件抛压衰竭", breadth: "广度修复", breakout: "收盘突破",
  space: "剩余空间", scope_confirmation: "市场共振确认", risk: "重大风险检查", etf: "ETF 资格",
};
type Event = OpenApiSchemas["MarketRecoveryEventRead"];
type Member = Event["members"][number];
type Coverage = OpenApiSchemas["MarketEventIndexRead"];

function Stage({ phase }: { phase: RecoveryTimelinePhase }) {
  return <StatusPill tone={phaseTone[phase]}>{recoveryPhaseLabel(phase)}</StatusPill>;
}

export function RecoveryMarketEvents({ access, onIndex }: { access: BoardAccess; onIndex: (symbol: string) => void }) {
  const query = useQuery({
    queryKey: ["recovery-market-events", access.owner],
    queryFn: ({ signal }) => readMarketRecoveryEvents(access.token, signal),
    staleTime: 120_000, refetchInterval: 180_000, retry: false,
  });
  const [eventId, setEventId] = useState("");
  const data = query.data;
  const events = data?.events ?? [];
  const selected = events.find(({ event_id }) => event_id === eventId)
    ?? events.find(({ ended_on }) => !ended_on) ?? events[0];
  return <Card asChild>
    <section aria-labelledby="recovery-event-title">
      <CardHeader>
        <CardTitle asChild><h2 id="recovery-event-title">宽基修复市场事件</h2></CardTitle>
        <CardDescription>同轮高相关的宽基信号归并为一条事件。按事件计数，展开核对各指数的阶段、条件与走势。</CardDescription>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {query.isPending ? <LoadingState>正在归并宽基修复事件</LoadingState> : query.isError
          ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : data && (data.status === "ok" || data.status === "partial") ? <>
            <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
              <span>观察范围 {data.start} 至 {data.as_of} 收盘</span>
              <span>{data.indexes.filter((index) => index.price_available && index.observed_on === data.as_of).length} / {data.indexes.length} 个指数同日收盘</span>
              {data.status === "partial" ? <StatusPill tone="degraded">部分数据待核验</StatusPill> : null}
            </div>
            <dl className="grid min-w-0 grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                ["市场事件", events.length],
                ["进行中", data.active_events],
                ["曾达右侧确认", data.confirmed_events],
                ["多指数共同事件", data.multi_index_events],
              ].map(([label, count]) => <div key={label} className="min-w-0 border-l pl-3">
                <dt className="text-sm text-muted-foreground">{label}</dt>
                <dd className="text-2xl font-semibold tabular-nums">{count}</dd>
              </div>)}
            </dl>
            {selected ? <>
              <FieldGroup layout="filters"><SelectField label="选择市场事件" className="sm:max-w-xl"
                value={selected.event_id} onChange={setEventId}
                options={events.map((event) => ({
                  value: event.event_id,
                  label: `${event.origin} · ${event.members.map(({ name }) => name).join("、")}`,
                }))} /></FieldGroup>
              <EventDetail key={selected.event_id} event={selected} asOf={data.as_of ?? selected.origin} onIndex={onIndex} />
            </> : <EmptyState title="观察范围内暂无宽基超跌事件" />}
            <details className="min-w-0 border-t pt-3">
              <summary className="cursor-pointer text-sm font-medium">查看归并规则和数据覆盖</summary>
              <p className="py-2 text-sm leading-relaxed text-muted-foreground">
                观察期须重叠，事件起点相差最多 {data.policy.maximum_origin_gap} 个交易日。
                按后发生信号之前 {data.policy.correlation_window} 个交易日的日收益计算 Pearson 相关，至少有 {data.policy.minimum_pairs} 个配对样本，
                且新成员与组内每个指数的相关系数都达到 {data.policy.minimum_correlation.toFixed(2)}。
                证据不足时保留单指数事件并标注待核验。单指数回放按各自样本独立展示。
              </p>
              <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="宽基数据覆盖">
                {data.indexes.map((index) => <li key={index.symbol}>{index.name} · {indexObservation(index, data.as_of)}</li>)}
              </ul>
            </details>
          </> : <EmptyState title={data?.status === "unconfigured" ? "尚未配置行情数据源" : "暂时无法读取宽基事件"}
            action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重新读取</Button>} />}
      </CardContent>
    </section>
  </Card>;
}

function indexObservation(index: Coverage, asOf?: string | null) {
  if (!index.price_available) return "收盘行情待齐";
  if (index.observed_on !== asOf) return `${index.observed_on ?? "日期待核验"} · 收盘滞后`;
  return index.status === "ok" ? "已读取" : "部分指标待齐";
}

function EventDetail({ event, asOf, onIndex }: { event: Event; asOf: string; onIndex: (symbol: string) => void }) {
  const end = event.ended_on ?? asOf;
  const plots = event.members.flatMap((member): MetricPlotSeries[] => member.prices.length ? [{
    id: member.symbol, name: member.name, unit: "number", unitLabel: "统一基准", chart: member.prices.length > 1 ? "line" : "points",
    color: indexColors[member.symbol], points: member.prices.map((point) => [point.day, point.rebased_close]),
  }] : []);
  const names = Object.fromEntries(event.members.map((member) => [member.symbol, member.name]));
  return <div className="flex min-w-0 flex-col gap-3">
    <Card variant="inset" density="compact">
      <CardContent className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2">
        <h3 className="text-sm font-semibold">{event.origin} 形成 · {event.members.length} 个指数</h3>
        <Stage phase={event.phase} />
        {event.confirmation_on ? <span className="text-xs text-muted-foreground">{event.confirmation_on} 首次右侧确认</span> : null}
        {event.ended_on ? <span className="text-xs text-muted-foreground">{event.ended_on} 结束</span> : null}
        {event.pending_correlation ? <StatusPill tone="degraded">部分相关性待核验</StatusPill> : null}
      </CardContent>
    </Card>
    {plots.length ? <>
      <p className="text-xs text-muted-foreground">各指数以同一事件起始日收盘为 100，共用坐标轴。点击图例可切换走势。</p>
      <ComparisonChart label="同一市场事件的宽基走势对照" range={{ start: event.origin, end }} plots={plots} compact tradingSessions
        reference={{ value: 100 }} />
    </> : <EmptyState title="事件起点收盘数据待齐，暂无可比走势" />}
    {plots.length > 0 && plots.length < event.members.length
      ? <p className="text-xs text-muted-foreground">缺少起始日收盘的指数在下方保留阶段记录。</p> : null}
    <Table aria-label="事件内各指数阶段对照" scrollLabel="宽基阶段横向对照区">
      <TableHeader><TableRow>
        <TableHead>指数</TableHead><TableHead>阶段与变化日期</TableHead><TableHead numeric>60 日回撤</TableHead>
        <TableHead numeric>广度五日变化（百分点）</TableHead><TableHead>日终依据</TableHead>
      </TableRow></TableHeader>
      <TableBody>{event.members.map((member) => <TableRow key={member.symbol}>
        <TableCell className="whitespace-nowrap font-medium">{member.name}</TableCell>
        <TableCell className="whitespace-nowrap"><div className="flex flex-wrap items-center gap-1"><Stage phase={member.phase.phase} />
          <span className="text-xs text-muted-foreground">{member.phase.day}</span></div></TableCell>
        <TableCell numeric>{formatHistoryValue(member.basis?.diagnostics?.signed_drawdown60, "percent")}</TableCell>
        <TableCell numeric>{formatHistoryValue(member.basis?.breadth_change5, "points")}</TableCell>
        <TableCell><MemberDetail member={member} onIndex={onIndex} /></TableCell>
      </TableRow>)}</TableBody>
    </Table>
    {event.links.length ? <details className="min-w-0">
      <summary className="cursor-pointer text-sm font-medium">查看各指数的归并依据</summary>
      <Table aria-label="归并时各指数日收益相关性" scrollLabel="收益相关性横向滚动区">
        <TableHeader><TableRow><TableHead>配对指数</TableHead><TableHead>归并日期</TableHead>
          <TableHead numeric>相关系数</TableHead><TableHead numeric>配对日数</TableHead></TableRow></TableHeader>
        <TableBody>{event.links.map((link) => <TableRow key={`${link.first}:${link.second}`}>
          <TableCell>{names[link.first]} / {names[link.second]}</TableCell><TableCell>{link.known_on}</TableCell>
          <TableCell numeric>{link.correlation.toFixed(3)}</TableCell><TableCell numeric>{link.paired_sessions}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details> : null}
  </div>;
}

function MemberDetail({ member, onIndex }: { member: Member; onIndex: (symbol: string) => void }) {
  const [open, setOpen] = useState(false);
  const [selectedDay, setDay] = useState(member.phase.day);
  const byDay = new Map((member.phase_measurements ?? []).map((point) => [point.day, point]));
  if (member.basis) byDay.set(member.basis.day, member.basis);
  const phaseNames = new Map(member.timeline.map((point) => [point.day, recoveryPhaseLabel(point.phase)]));
  const day = byDay.has(selectedDay) ? selectedDay : member.basis?.day ?? "";
  const basis = byDay.get(day);
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild><Button variant="outline" size="sm" aria-label={`查看${member.name}阶段依据`}>查看依据</Button></DialogTrigger>
    <DialogContent size="detail">
      <DialogHeader>
        <DialogTitle>{member.name} · 阶段依据</DialogTitle>
        <DialogDescription>{member.origin} 进入观察。{basis ? `所选证据对应 ${basis.day} 收盘。` : "判定数据待核验。"}</DialogDescription>
      </DialogHeader>
      {byDay.size > 1 ? <FieldGroup layout="filters"><SelectField label="证据日期" className="sm:max-w-xs" value={day} onChange={setDay}
        options={[...byDay.keys()].map((date) => ({ value: date, label: `${date} · ${phaseNames.get(date) ?? "最近观察"}` }))} /></FieldGroup> : null}
      {basis ? <dl className="grid min-w-0 grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          ["回撤历史分位", formatHistoryValue(basis.diagnostics?.lower_percentile, "percent")],
          ["20 日均线广度", formatHistoryValue(basis.breadth20, "percent")],
          ["收盘价", formatHistoryValue(basis.close, "index")],
          ["此前五日最高", formatHistoryValue(basis.previous_high5, "index")],
        ].map(([label, value]) => <div key={label}><dt className="text-xs text-muted-foreground">{label}</dt>
          <dd className="text-sm font-medium tabular-nums">{value}</dd></div>)}
      </dl> : null}
      {basis ? <dl className="grid min-w-0 grid-cols-2 gap-3 sm:grid-cols-4">
        {Object.entries(gateLabels).map(([key, title]) => {
          const passed = basis.gates[key];
          return <div key={key} className="min-w-0"><dt className="text-xs text-muted-foreground">{title}</dt>
            <dd><StatusPill tone={passed == null ? "degraded" : passed ? "ok" : key === "risk" ? "failed" : "neutral"}>
              {passed == null ? "待核验" : passed ? "已满足" : "未满足"}
            </StatusPill></dd></div>;
        })}
      </dl> : null}
      <Table aria-label="指数阶段变化记录" scrollLabel="指数阶段变化滚动区">
        <TableHeader><TableRow><TableHead>日期</TableHead><TableHead>阶段</TableHead><TableHead>变化依据</TableHead></TableRow></TableHeader>
        <TableBody>{member.timeline.map((point) => <TableRow key={`${point.day}:${point.phase}`}>
          <TableCell>{point.day}</TableCell><TableCell>{recoveryPhaseLabel(point.phase)}</TableCell>
          <TableCell>{recoveryTransitionReasons[point.reason] ?? "详见当日判定"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
      <div><Button asChild variant="outline" size="sm"><Link href={`?recovery=${encodeURIComponent(member.symbol)}#recovery-state`} onClick={() => {
        onIndex(member.symbol);
        setOpen(false);
      }}>打开指数监测</Link></Button></div>
    </DialogContent>
  </Dialog>;
}
