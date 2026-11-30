import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldLabel } from "@/components/ui/field";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { fetchLeadingStudy, type LeadingReview, type LeadingStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { leadingNames } from "./leading-plan-fields";
import { LeadingReplay } from "./leading-replay";
import { downloadResearchJson } from "./research-download";
import type { JudgmentAccess } from "./research-evidence";

const LeadingAttributionChart = dynamic(() => import("./leading-attribution-chart").then((module) => module.LeadingAttributionChart), { ssr: false });

const phases = { early: "萌芽", confirmed: "确认", expanding: "扩散", climax: "高广度加速", fading: "退潮" };
const states = { cash: "现金观察", observe: "条件观察", research: "研究候选", source_unavailable: "来源当前不可用" };
const shapeStates = { candidate: "候选", pending: "等待确认", no_signal: "条件未满足", insufficient: "资料待齐" };
const blockers: Record<string, string> = { market: "市场环境", industry: "行业强度或广度", eligible: "股票池资格", residual_rank: "残差排名",
  stock_trend: "个股趋势", extension: "ATR 偏离", negative_event: "负面信息", breakout: "此前高点突破", confirmation: "连续确认",
  pullback: "回踩修复", medium_trend: "中期趋势", structure_broken: "回踩结构失效", stock_acceleration: "个股加速",
  sector_acceleration: "行业加速", breadth_expansion: "行业广度", short_residual: "短期残差增强",
  listing_history: "上市交易日不足或待核", cohort: "同行有效样本不足或待核", positive_residual: "残差动量未转正", crowding: "拥挤风险待核" };
const bands: Record<string, string> = { low: "较低", middle: "中等", high: "较高", extreme: "极端" };
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const display = (value: number | null | undefined, format = decimal) => value == null ? "待齐" : format.format(value);

export function LeadingMomentumSummary({ access, versionId, review }: { access: JudgmentAccess; versionId: string; review: LeadingReview }) {
  const [open, setOpen] = useState(false);
  const query = useQuery({ queryKey: ["leading-momentum-study", access.owner, access.id, versionId],
    queryFn: ({ signal }) => fetchLeadingStudy(access.token, access.id, versionId, signal), enabled: open, retry: false });
  const unavailable = review.state === "source_unavailable" || query.data?.review.state === "source_unavailable";
  return <section className="flex min-w-0 flex-col gap-3 border-t border-border pt-3 text-sm" aria-label="主线龙头">
    <div className="flex flex-wrap items-center gap-2"><h4 className="font-semibold">{strategyDisplayCode(review.shape)} · {leadingNames[review.shape]}</h4>
      <Badge variant={unavailable ? "destructive" : "outline"}>{unavailable ? states.source_unavailable : states[review.state]}</Badge>
      <span className="text-muted-foreground">{review.formed_on} · {review.model_count} 只可估计 · {unavailable ? 0 : review.candidate_count} 个候选</span>
    </div>
    <div className="flex flex-wrap gap-2"><Button type="button" variant="outline" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "收起主线研究" : "查看主线研究"}</Button>
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${access.id}?evidence=${review.evidence_id}#evidence`}>查看快照来源</Link></Button></div>
    {open ? <>
      {query.isPending ? <LoadingState>正在读取研究快照</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data ? <>
        <Button className="w-fit" type="button" variant="outline" size="sm"
          onClick={() => downloadResearchJson(`leading-momentum-${query.data.result.formed_on}.json`, query.data)}>下载主线研究快照</Button>
        <LeadingMomentumDetail study={query.data} unavailable={unavailable} />
        {access.canManage && !unavailable ? <LeadingReplay access={access} versionId={versionId} study={query.data} /> : null}
      </> : null}
    </> : null}
  </section>;
}

export function LeadingMomentumDetail({ study, unavailable }: { study: LeadingStudyDetail; unavailable?: boolean }) {
  const [selected, setSelected] = useState(study.review.shape);
  const id = useId();
  const [industry, setIndustry] = useState("all");
  const [candidates, setCandidates] = useState(false);
  const [attributed, setAttributed] = useState("");
  const core = study.plan.policy?.profile === "c_core";
  const sectors = [...study.result.sectors].sort((a, b) => (a.rank ?? Infinity) - (b.rank ?? Infinity));
  const stocks = study.result.stocks.filter((row) => (industry === "all" || row.sector === industry) &&
    (!candidates || row.shapes.some((signal) => signal.shape === selected && signal.state === "candidate")));
  const chart = stocks.find((row) => row.symbol === attributed && row.attribution?.length);
  const successfulSectors = sectors.filter((row) => row.leader === true).length;
  return <div className="flex min-w-0 flex-col gap-3">
    {unavailable ? <Alert><AlertDescription>来源当前不可用，以下为冻结时的历史记录。</AlertDescription></Alert> : null}
    <p className="text-muted-foreground">{formatChinaDateTime(study.result.as_of)}（北京时间） · {core ? "主线龙头核心口径" : "历史口径"} · 基准 {study.result.benchmark} · {study.result.market_state ?? "市场待齐"}{study.result.market_veto ? " · 新增准入暂停" : ""}</p>
    <p className="text-muted-foreground">估计 {study.plan.policy?.estimation} 日，形成 {study.plan.policy?.formation} 日 · 反馈 {study.result.feedback_windows.join("、")} 日 · 持有对照 {study.result.holding_windows.join("、")} 日</p>
    <p>{successfulSectors} 个合格主线 · {study.result.stocks.filter((row) => row.shapes.some((item) => item.shape === selected && item.state === "candidate")).length} 个 {selected} 候选</p>
    <div className="grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <Field><FieldLabel htmlFor={id}>观察形态</FieldLabel><Select value={selected} onValueChange={(value) => setSelected(value as typeof selected)}>
        <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{Object.entries(leadingNames).map(([key, label]) => <SelectItem key={key} value={key}>{strategyDisplayCode(key)} · {label}</SelectItem>)}</SelectGroup></SelectContent>
      </Select></Field>
      <Field><FieldLabel htmlFor={`${id}-industry`}>筛选行业</FieldLabel><Select value={industry} onValueChange={setIndustry}>
        <SelectTrigger id={`${id}-industry`} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup><SelectItem value="all">全部行业</SelectItem>
          {sectors.map((row) => <SelectItem value={row.code} key={row.code}>{row.name}</SelectItem>)}</SelectGroup></SelectContent>
      </Select></Field>
      <Field orientation="horizontal" className="min-h-9 items-center">
        <Checkbox id={`${id}-candidates`} checked={candidates} onCheckedChange={(value) => setCandidates(value === true)} />
        <FieldLabel htmlFor={`${id}-candidates`}>仅显示研究候选</FieldLabel>
      </Field>
    </div>
    {stocks.length ?    <Table aria-label="个股残差动量与信号">
      <TableCaption>残差动量采用标准化分数。计划交易日以锁定的日历为准，成交情况在历史回放中查看。</TableCaption>
      <TableHeader><TableRow>{["证券", "原始 / 残差名次", "残差动量", "Slope20 / 加速度", "ATR 偏离", "信号日与下一交易日"].map((name) => <TableHead key={name}>{name}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{stocks.map((row) => {
        const signal = row.shapes.find((item) => item.shape === selected);
        return <TableRow key={row.symbol}>
          <TableCell>{row.name}<span className="block text-muted-foreground">{row.symbol} · {row.sector}</span>
            {row.attribution?.length ? <Button type="button" variant="link" size="sm" className="h-auto px-0"
              aria-pressed={attributed === row.symbol}
              onClick={() => setAttributed(attributed === row.symbol ? "" : row.symbol)}>查看 {row.name} 归因</Button> : null}</TableCell>
          <TableCell className="tabular-nums">{row.raw_rank ?? "—"} / {row.rm_rank ?? "—"}
            {core ? <span className="block text-muted-foreground">{row.peer_count ?? "—"} 只有效同行</span> : null}</TableCell>
          <TableCell className="tabular-nums">{display(row.residual?.rm)}
            {core && row.residual ? <span className="block text-muted-foreground">RM5 {display(row.residual.rm5)} · RM10 {display(row.residual.rm10)} · RM60 {display(row.rm60)}</span> : null}
            {row.residual ? <details><summary>回归诊断</summary><span className="block">市场 β {display(row.residual.model.market_beta)} · 行业 β {display(row.residual.model.industry_beta)}</span>
              <span className="block">样本 {row.residual.model.observations} · 残差波动 {display(row.residual.model.residual_sigma, percent)}</span>
              {core ? <><span className="block">估计 {row.fit_start ?? "—"} 至 {row.fit_end ?? "—"}</span>
                <span className="block">正残差占比 {display(row.residual.positive_ratio, percent)} · 趋势拟合度 {display(row.trend_quality)}</span></> : null}
              <span className="block">滞后一阶相关 {display(row.residual.model.residual_lag1)} · 两段 β 最大差 {display(row.residual.model.beta_split_change)}</span>
            </details> : null}
          </TableCell>
          <TableCell className="tabular-nums">{display(row.slope20)} / {display(row.acceleration)}</TableCell>
          <TableCell className="tabular-nums">{display(row.extension)} {row.extension_band ? bands[row.extension_band] : ""}</TableCell>
          <TableCell>{signal ? <><Badge variant="outline">{shapeStates[signal.state]}</Badge>
            <span className="block">{signal.blockers.map((code) => blockers[code] ?? "待核对").join("、")}</span>
            {signal.trigger_level != null ? <span className="block text-muted-foreground">触发位 {display(signal.trigger_level)}</span>
              : selected === "C1" && row.prior_high != null ? <span className="block text-muted-foreground">此前高点 {display(row.prior_high)}</span> : null}
            {signal.entry_low != null && signal.entry_high != null ? <span className="block text-muted-foreground">复权入场区间 {display(signal.entry_low)}～{display(signal.entry_high)}</span> : null}
            {signal.origin ? <span className="block">触发日 {signal.origin}</span> : null}
            {signal.signal_at ? <span className="block">形成 {formatChinaDateTime(signal.signal_at)}</span> : null}
            {signal.next_open_at ? <span className="block">计划开盘 {formatChinaDateTime(signal.next_open_at)}</span> : null}
          </> : null}</TableCell>
        </TableRow>;
      })}</TableBody>
    </Table> : <EmptyState title="当前筛选暂无证券">可查看其他行业或取消候选筛选。</EmptyState>}
    {chart?.attribution ? <LeadingAttributionChart points={chart.attribution} name={chart.name} /> : null}
    <details open={core}><summary className="cursor-pointer font-medium">行业强度与广度</summary>
      <Table aria-label="行业强度与广度"><TableHeader><TableRow>{["行业与指数", "RS20 名次", "RS20", "绝对动量", "Breadth20", ...(core ? ["近 5 日强势天数", "广度 5 日变化", "阶段"] : []), "主线门槛"].map((name) => <TableHead key={name}>{name}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{sectors.map((row) => <TableRow key={row.code}>
          <TableCell>{row.name}<span className="block text-muted-foreground">{row.index}</span></TableCell><TableCell>{row.rank ?? "—"}</TableCell>
          <TableCell className="tabular-nums">{display(row.rs20, percent)}</TableCell><TableCell className="tabular-nums">{display(row.absolute20, percent)}</TableCell>
          <TableCell className="tabular-nums">{display(row.breadth20, percent)}</TableCell>
          {core ? <><TableCell>{row.persistence5 ?? "待齐"}</TableCell>
            <TableCell className="tabular-nums">{display(row.breadth_change5, percent)}</TableCell>
            <TableCell>{row.phase ? phases[row.phase] : "—"}</TableCell></> : null}<TableCell>{row.leader == null ? "待齐" : row.leader ? "满足" : "未满足"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details>
  </div>;
}
