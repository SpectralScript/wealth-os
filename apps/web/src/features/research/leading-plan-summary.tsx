import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fetchLeadingStudy, type LeadingReview, type LeadingStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { leadingNames } from "./leading-plan-fields";
import { LeadingReplay } from "./leading-replay";
import type { JudgmentAccess } from "./research-evidence";

const states = { cash: "现金观察", observe: "条件观察", research: "研究候选", source_unavailable: "来源当前不可用" };
const shapeStates = { candidate: "候选", pending: "等待确认", no_signal: "条件未满足", insufficient: "资料待齐" };
const blockers: Record<string, string> = { market: "市场环境", industry: "行业强度或广度", eligible: "股票池资格", residual_rank: "残差排名",
  stock_trend: "个股趋势", extension: "ATR 偏离", negative_event: "负面信息", breakout: "此前高点突破", confirmation: "连续确认",
  pullback: "回踩修复", medium_trend: "中期趋势", structure_broken: "回踩结构失效", stock_acceleration: "个股加速",
  sector_acceleration: "行业加速", breadth_expansion: "广度扩张", short_residual: "短期残差增强" };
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
    <div className="flex flex-wrap items-center gap-2"><h4 className="font-semibold">{review.shape} · {leadingNames[review.shape]}</h4>
      <Badge variant={unavailable ? "destructive" : "outline"}>{unavailable ? states.source_unavailable : states[review.state]}</Badge>
      <span className="text-muted-foreground">{review.formed_on} · {review.model_count} 只可估计 · {unavailable ? 0 : review.candidate_count} 个候选</span>
    </div>
    <div className="flex flex-wrap gap-2"><Button type="button" variant="outline" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "收起主线研究" : "查看主线研究"}</Button>
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${access.id}?evidence=${review.evidence_id}#evidence`}>核对截面来源</Link></Button></div>
    {open ? <>
      {query.isPending ? <LoadingState>正在读取冻结截面</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data ? <>
        <LeadingMomentumDetail study={query.data} unavailable={unavailable} />
        {access.canManage && !unavailable ? <LeadingReplay access={access} versionId={versionId} study={query.data} /> : null}
      </> : null}
    </> : null}
  </section>;
}

export function LeadingMomentumDetail({ study, unavailable }: { study: LeadingStudyDetail; unavailable?: boolean }) {
  const [selected, setSelected] = useState(study.review.shape);
  const id = useId();
  return <div className="flex min-w-0 flex-col gap-3">
    {unavailable ? <Alert><AlertDescription>来源当前不可用，以下为冻结时的历史记录。</AlertDescription></Alert> : null}
    <p className="text-muted-foreground">{formatChinaDateTime(study.result.as_of)}（北京时间） · 基准 {study.result.benchmark} · {study.result.market_state ?? "市场待齐"}{study.result.market_veto ? " · 新增准入暂停" : ""}</p>
    <p className="text-muted-foreground">估计 {study.plan.policy?.estimation} 日，形成 {study.plan.policy?.formation} 日 · 反馈 {study.result.feedback_windows.join("、")} 日 · 持有对照 {study.result.holding_windows.join("、")} 日</p>
    <Field><FieldLabel htmlFor={id}>观察形态</FieldLabel><Select value={selected} onValueChange={(value) => setSelected(value as typeof selected)}>
      <SelectTrigger id={id} className="sm:max-w-xs"><SelectValue /></SelectTrigger>
      <SelectContent><SelectGroup>{Object.entries(leadingNames).map(([key, label]) => <SelectItem key={key} value={key}>{key} · {label}</SelectItem>)}</SelectGroup></SelectContent>
    </Select></Field>
    <Table aria-label="个股残差动量与信号">
      <TableCaption>残差动量为标准化分数。计划会话按冻结日历列出，成交另行回放。</TableCaption>
      <TableHeader><TableRow>{["证券", "原始 / 残差名次", "残差动量", "Slope20 / 加速度", "ATR 偏离", "形成与下一会话"].map((name) => <TableHead key={name}>{name}</TableHead>)}</TableRow></TableHeader>
      <TableBody>{study.result.stocks.map((row) => {
        const signal = row.shapes.find((item) => item.shape === selected);
        return <TableRow key={row.symbol}>
          <TableCell>{row.name}<span className="block text-muted-foreground">{row.symbol} · {row.sector}</span></TableCell>
          <TableCell className="tabular-nums">{row.raw_rank ?? "—"} / {row.rm_rank ?? "—"}</TableCell>
          <TableCell className="tabular-nums">{display(row.residual?.rm)}
            {row.residual ? <details><summary>回归诊断</summary><span className="block">市场 β {display(row.residual.model.market_beta)} · 行业 β {display(row.residual.model.industry_beta)}</span>
              <span className="block">样本 {row.residual.model.observations} · 残差波动 {display(row.residual.model.residual_sigma, percent)}</span>
              <span className="block">滞后一阶相关 {display(row.residual.model.residual_lag1)} · 两段 β 最大差 {display(row.residual.model.beta_split_change)}</span>
            </details> : null}
          </TableCell>
          <TableCell className="tabular-nums">{display(row.slope20)} / {display(row.acceleration)}</TableCell>
          <TableCell className="tabular-nums">{display(row.extension)} {row.extension_band ? bands[row.extension_band] : ""}</TableCell>
          <TableCell>{signal ? <><Badge variant="outline">{shapeStates[signal.state]}</Badge>
            <span className="block">{signal.blockers.map((code) => blockers[code] ?? "待核对").join("、")}</span>
            {selected === "C1" && row.prior_high != null ? <span className="block text-muted-foreground">此前 20 日高点 {display(row.prior_high)}</span> : null}
            {signal.origin ? <span className="block">触发日 {signal.origin}</span> : null}
            {signal.signal_at ? <span className="block">形成 {formatChinaDateTime(signal.signal_at)}</span> : null}
            {signal.next_open_at ? <span className="block">计划开盘 {formatChinaDateTime(signal.next_open_at)}</span> : null}
          </> : null}</TableCell>
        </TableRow>;
      })}</TableBody>
    </Table>
    <details><summary className="cursor-pointer font-medium">行业强度与广度</summary>
      <Table aria-label="行业强度与广度"><TableHeader><TableRow>{["行业与指数", "RS20 名次", "RS20", "绝对动量", "Breadth20", "主线门槛"].map((name) => <TableHead key={name}>{name}</TableHead>)}</TableRow></TableHeader>
        <TableBody>{study.result.sectors.map((row) => <TableRow key={row.code}>
          <TableCell>{row.name}<span className="block text-muted-foreground">{row.index}</span></TableCell><TableCell>{row.rank ?? "—"}</TableCell>
          <TableCell className="tabular-nums">{display(row.rs20, percent)}</TableCell><TableCell className="tabular-nums">{display(row.absolute20, percent)}</TableCell>
          <TableCell className="tabular-nums">{display(row.breadth20, percent)}</TableCell><TableCell>{row.leader == null ? "待齐" : row.leader ? "满足" : "未满足"}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </details>
  </div>;
}
