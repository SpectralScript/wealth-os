import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";
import { useId, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import type { HoldingReport } from "@/lib/api/holding-research";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints, reportNumber } from "@/features/metrics/metric-history-data";
import { formatChinaDateTime } from "@/lib/time";

import { holdingLabel as display } from "./holding-labels";

const variants = { baseline: "无提前时间退出", fixed_time: "固定时间", time_price: "时间＋价格反馈", time_residual: "时间＋残差收益" };
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const fmt = (value: number | string | null) => value == null ? "—" : number.format(Number(value));
const pct = (value: number | string | null) => value == null ? "—" : percent.format(Number(value));
const asR = (value: number | null) => value == null ? "—" : `${fmt(value)} R`;
const stamp = (value: string | null) => value ? formatChinaDateTime(value) : "—";

export function HoldingResults({ report, windows, project }: { report: HoldingReport; windows: number[]; project: string }) {
  const stockLabel = useStockLabel();
  const id = useId();
  const [horizon, setHorizon] = useState(String(windows[windows.length - 1]));
  const [selected, setSelected] = useState(report.cases[0]?.case_id ?? "");
  const row = report.cases.find((item) => item.case_id === selected);
  const feedback: HistoryDataset | undefined = row ? {
    name: stockLabel(row.symbol), description: "原研究制品中实际模拟成交后的各个观察窗口", frequency: "研究窗口",
    points: metricPoints(row.feedback.flatMap((item) => item.through ? [{ ...item, date: item.through }] : []),
      (item) => item.date, (item) => ({
        favorable: reportNumber(item.mfe_r), adverse: reportNumber(item.mae_r), close: reportNumber(item.close_r),
        residual: reportNumber(item.residual_sum), ranges: item.ranges_observed, residuals: item.residuals_observed,
      }), (item) => `${item.sessions} 个交易日 · ${display(item.state)}`),
  } : undefined;
  const history = (key: string, label: string, unit: HistoryMetric["unit"], value: string | number) =>
    <MetricHistoryButton subject={feedback} metric={{ key, label, unit, chart: "points" }}>{value}</MetricHistoryButton>;
  const comparisons = report.comparisons.filter((item) => item.horizon === Number(horizon));
  return <ContentLayout>
    <ContentLayout layout="pair" spacing="compact">
      <Field><FieldLabel htmlFor={`${id}-horizon`}>持有对照上限</FieldLabel>
        <Select value={horizon} onValueChange={setHorizon}>
          <SelectTrigger id={`${id}-horizon`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{windows.map((days) =>
            <SelectItem value={String(days)} key={days}>{days} 个交易日</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
      <Field><FieldLabel htmlFor={`${id}-case`}>候选详情</FieldLabel>
        <Select value={selected} onValueChange={setSelected}>
          <SelectTrigger id={`${id}-case`} className="w-full"><SelectValue placeholder="选择要核对的候选" /></SelectTrigger>
          <SelectContent><SelectGroup>{report.cases.map((item) =>
            <SelectItem value={item.case_id} key={item.case_id}>{stockLabel(item.symbol)} · {item.case_id} · {display(item.confirmation_state)}</SelectItem>
          )}</SelectGroup></SelectContent>
        </Select>
      </Field>
    </ContentLayout>
    <Table aria-label="四组时间退出的成本后对照">
      <TableCaption>净收益使用同额模拟本金。基线持有至所选上限，配对差只比较同时取得净收益的同一候选。</TableCaption>
      <TableColumns columns={["退出方案", "成交 / 现金", "完成 / 待齐", "计划提前", "净收益均值", "配对差 / 样本", "平均持有交易日"]} />
      <TableBody>{comparisons.map((item) => <TableRow key={item.variant}>
        <TableCell>{variants[item.variant]}</TableCell><TableCell>{item.entered} / {item.cash}</TableCell>
        <TableCell>{item.measured} / {item.unknown}</TableCell><TableCell>{item.shortened}</TableCell>
        <TableCell>{pct(item.mean_net)}</TableCell><TableCell>{pct(item.paired_delta)} / {item.paired_count}</TableCell>
        <TableCell>{fmt(item.mean_holding_sessions)}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    {row ? <section aria-label="候选的三个时钟" className="flex flex-col gap-3 border-t pt-3">
      <InlineGroup><h4 className="font-medium">{stockLabel(row.symbol)} · {row.case_id}</h4>
        <Badge variant="outline">{display(row.confirmation_state)}</Badge></InlineGroup>
      <FactGrid columns={3} className="gap-3 text-sm">
        <div><dt className="text-muted-foreground">确认时钟</dt><dd>发现于 {stamp(row.discovered_at)}</dd>
          <dd>确认于 {stamp(row.confirmed_at)}</dd>
          <dd>已用 {fmt(row.confirmation_sessions)} 个交易日 · 截止 {row.confirmation_deadline ?? "—"}</dd></div>
        <div><dt className="text-muted-foreground">反馈时钟</dt>
          <dd>实际模拟成交 {stamp(row.entry?.filled_at ?? null)}</dd>
          <dd>成交价 {fmt(row.entry?.price ?? null)} 元 · 初始风险距离 {fmt(row.risk_distance)} 元</dd></div>
        <div><dt className="text-muted-foreground">持有时钟</dt>
          <dd>从实际模拟成交起算</dd>
          <dd>当前比较上限 {horizon} 个交易日</dd></div>
      </FactGrid>
      {row.confirmation ? <p className="break-words text-sm">
        {row.confirmation.reason} · <Link className="underline underline-offset-4" href={`/research/projects/${project}?evidence=${row.confirmation.evidence_id}#evidence`}>核对确认来源</Link>
      </p> : null}
      {row.entry ? <p className="text-sm text-muted-foreground">计划入场 {stamp(row.entry.scheduled_at)} · {display(row.entry.status)} · {row.entry.quantity} 份</p> : null}
      {row.feedback.length ? <Table aria-label="成交后早期反馈">
        <TableCaption>沿最长基线持有路径统计反馈。成交日只纳入实际模拟成交后的区间，极值资料缺失时仍可核对已验证的收盘反馈。</TableCaption>
        <TableColumns columns={["反馈窗口", "到期会话", "区间 / 残差覆盖", "最大有利变动", "最大不利变动", "收盘反馈 / 分组", "累计残差"]} />
        <TableBody>{row.feedback.map((item) => <TableRow key={item.sessions}>
          <TableCell>{item.sessions} 日 · {display(item.state)}</TableCell><TableCell>{item.through ?? "—"}</TableCell>
          <TableCell>{history("ranges", "反馈窗口的价格覆盖", "count", item.ranges_observed)} / {history("residuals", "反馈窗口的残差覆盖", "count", item.residuals_observed)}</TableCell><TableCell>{history("favorable", "最大有利变动（R）", "number", asR(item.mfe_r))}</TableCell>
          <TableCell>{history("adverse", "最大不利变动（R）", "number", asR(item.mae_r))}</TableCell><TableCell>{history("close", "收盘反馈（R）", "number", asR(item.close_r))} / {item.bucket ? display(item.bucket) : "—"}</TableCell>
          <TableCell>{history("residual", "窗口累计残差", "percent", pct(item.residual_sum))}</TableCell>
        </TableRow>)}</TableBody>
      </Table> : <EmptyState title="暂无成交后反馈">反馈与持有时钟将在模拟成交后起算。</EmptyState>}
      {row.variants.length ? <Table aria-label="当前候选模拟退出">
        <TableColumns columns={["方案", "规则与判断时间", "计划退出 / 实际退出", "已售 / 剩余", "费用（元）", "净收益", "成交状态"]} />
        <TableBody>{row.variants.filter((item) => item.horizon === Number(horizon)).map((item) => <TableRow key={item.variant}>
          <TableCell>{variants[item.variant]}</TableCell><TableCell>{display(item.rule_state)} <span className="block">{stamp(item.decided_at)}</span></TableCell>
          <TableCell>{stamp(item.execution.scheduled_exit_at)}<span className="block">{stamp(item.execution.exit_at)}</span></TableCell>
          <TableCell>{item.execution.sold} / {item.execution.remaining}</TableCell><TableCell>{fmt(item.execution.fees)}</TableCell>
          <TableCell>{pct(item.execution.net_return)}</TableCell><TableCell>{display(item.execution.status)}
            {item.execution.reason ? <span className="block text-muted-foreground">{item.execution.reason}</span> : null}</TableCell>
        </TableRow>)}</TableBody>
      </Table> : null}
    </section> : null}
    {report.landmarks.length ? <details>
      <summary className="cursor-pointer text-sm font-medium">按早期反馈分组的后续收益</summary>
      <Table aria-label="早期反馈时点后的条件收益">
        <TableCaption>从观察窗收盘到最长基线实际退出的价格变化。成本后全交易结果单列在退出对照中。</TableCaption>
        <TableColumns columns={["反馈窗口", "收盘反馈分组", "已知后续 / 观察", "后续价格收益均值"]} />
        <TableBody>{report.landmarks.map((item) => <TableRow key={`${item.window}/${item.bucket}`}>
          <TableCell>{item.window} 日</TableCell><TableCell>{display(item.bucket)}</TableCell>
          <TableCell>{item.resolved} / {item.observations}</TableCell><TableCell>{pct(item.mean_forward_return)}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details> : null}
  </ContentLayout>;
}
