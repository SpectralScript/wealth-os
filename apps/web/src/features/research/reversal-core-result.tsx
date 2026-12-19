"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import dynamic from "next/dynamic";
import { useId, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { ReversalStudyDetail } from "@/lib/api/research-judgments";
import { businessNumberLabel } from "@/lib/business-number";
import { formatChinaDateTime } from "@/lib/time";

import { reversalGates, reversalPct } from "./reversal-result";

const ReversalAttributionChart = dynamic(() => import("./reversal-attribution-chart").then((module) => module.ReversalAttributionChart), { ssr: false });

const reversalPhases = {
  PH0: "尚未形成事件", PH1: "异常下跌", PH2: "卖压衰竭", PH3: "右侧确认", PH4: "模拟持有", PH5: "事件结束",
} as const;
export const reversalPhaseLabel = (phase: keyof typeof reversalPhases) =>
  businessNumberLabel("REV", phase.slice(2), reversalPhases[phase]);

export const reversalExitReasons: Record<string, string> = {
  oversold: "识别异常下跌", new_low: "刷新事件低点", selling_exhaustion: "卖压衰竭", confirmed: "右侧确认",
  risk: "触发风险限制", data_gap: "依赖行情缺失", expired: "观察期结束", filled: "完成模拟买入",
  entry_cancelled: "入场取消", repair_failed: "跌破价格失效线", residual_failed: "残差跌破冻结低点",
  early_feedback: "两日残差修复不足", value_invalidated: "价值假设证伪", systemic_risk: "系统性风险",
  sector_deteriorated: "行业持续转弱", converged: "残差达到修复目标", trailing_stop: "跌破移动保护线",
  holding_limit: "持有到期",
};
const grades: Record<string, string> = {
  G1: "非信息性抛售", G2: "暂时性事件", G3: "冲击原因待证", G4: "持续价值恶化", G5: "重大治理风险",
};
export function reversalGradeLabel(code: string | null | undefined) {
  if (!code) return "冲击分级待核对";
  return Object.hasOwn(grades, code) ? businessNumberLabel("REV-GRD", code.slice(1), grades[code]) : `${code} · 冲击分级待核对`;
}
export const reversalNumber = (value: number | null | undefined) => value == null ? "—" : new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 }).format(value);

export function ReversalCoreResult({ result }: { result: ReversalStudyDetail["result"] }) {
  const picks = [...result.stocks].sort((a, b) => (a.trace?.z10 ?? Infinity) - (b.trace?.z10 ?? Infinity));
  const [symbol, setSymbol] = useState("");
  const selected = picks.find((stock) => stock.symbol === symbol) ?? picks[0];
  const trace = selected?.trace;
  const id = useId();
  if (!selected || !trace) return null;
  const geometry = trace.geometry;
  const confirmation = selected.signals.find((row) => row.variant === "full");
  const values: [string, string][] = [
    ["10 日标准化残差 Z", reversalNumber(trace.z10)],
    ["10 日累计残差 / 横截面分位", `${reversalPct(selected.scores.day_10?.cumulative_residual)} / ${reversalPct(trace.percentile10)}`],
    ["特异性下跌占比", reversalPct(trace.idiosyncratic_ratio)],
    ["5 日 / 20 日残差", `${reversalPct(trace.residual5)} / ${reversalPct(trace.residual20)}`],
    ["市场近 5 日收益", reversalPct(trace.market_return5)],
    ["20 日成交额中位数", trace.amount20 == null ? "—" : `${reversalNumber(trace.amount20 / 1e4)} 万元`],
    ...(selected.model ? [
      ["市场 / 行业 Beta", `${reversalNumber(selected.model.market_beta)} / ${reversalNumber(selected.model.industry_beta)}`],
      ["估计窗有效交易日", reversalNumber(selected.model.observations)],
    ] as [string, string][] : []),
  ];
  const fields: [string, string][] = geometry ? [
    ["修复比例", reversalPct(geometry.recovery)],
    ["中性市场情景剩余空间", reversalPct(geometry.anticipated_upside)],
    ["成本后情景收益风险比", reversalNumber(geometry.reward_risk)],
    ["复权价格失效线", reversalNumber(geometry.stop)],
    ["未复权模拟入场上限", reversalNumber(geometry.raw_ratio == null ? null : geometry.maximum_adjusted * geometry.raw_ratio)],
  ] : [];
  return <ContentLayout>
    <Field><FieldLabel htmlFor={id}>复核标的</FieldLabel>
      <Select value={selected.symbol} onValueChange={setSymbol}><SelectTrigger id={id} className="sm:max-w-xs"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{picks.map((stock) =>
          <SelectItem key={stock.symbol} value={stock.symbol}>{stock.name} · {stock.symbol}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <InlineGroup align="stretch">
      <Badge variant={selected.state === "blocked" ? "destructive" : "outline"}>{reversalPhaseLabel(trace.phase)}</Badge>
      <Badge variant="outline">{reversalGradeLabel(trace.event_grade)}</Badge>
      {trace.event_tag ? <Badge variant="secondary">{trace.event_tag} · 事件证据</Badge> : null}
      {confirmation?.earliest_open ? <span className="text-muted-foreground">最早模拟开盘 {formatChinaDateTime(confirmation.earliest_open)}</span> : null}
    </InlineGroup>
    {trace.path.length ? <ReversalAttributionChart points={trace.path} /> : null}
    <FactGrid columns={2} className="gap-2">{[...values, ...fields].map(([label, value]) => <div key={label}>
      <dt className="text-muted-foreground">{label}</dt><dd className="tabular-nums">{value}</dd>
    </div>)}</FactGrid>
    <details><summary className="cursor-pointer font-medium">准入条件</summary>
      <FactGrid columns={2} className="mt-2 gap-2">{Object.entries(selected.gates).map(([key, value]) => <InlineGroup key={key} align="stretch">
        <dt>{reversalGates[key] ?? key}</dt><dd><Badge variant="outline">{value == null ? "待核对" : value ? "通过" : "未通过"}</Badge></dd>
      </InlineGroup>)}</FactGrid>
    </details>
    {trace.timeline.length ? <ol className="flex flex-wrap gap-x-4 gap-y-2 text-muted-foreground" aria-label="反转阶段路径">
      {trace.timeline.map((point, i) => <li key={`${point.day}-${point.phase}-${i}`}>{point.day} · {reversalPhaseLabel(point.phase)}
        {reversalExitReasons[point.reason] && reversalExitReasons[point.reason] !== reversalPhases[point.phase] ? ` · ${reversalExitReasons[point.reason]}` : ""}</li>)}
    </ol> : null}
  </ContentLayout>;
}
