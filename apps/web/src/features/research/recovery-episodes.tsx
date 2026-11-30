import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { RecoveryStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { recoveryPhaseLabel, recoveryPhases, recoveryTransitionReasons } from "./recovery-labels";

const episodeStates = { observing: "观察中", confirmed: "已确认", continued: "已延续", failed: "修复失效", expired: "观察到期", completed: "观察完成" };
const failures: Record<string, string> = { systemic_risk: "系统性风险", local_risk: "行业风险", review_reversed: "风险复核转差",
  repair_low_broken: "跌破修复低点", breadth_deteriorated: "广度重新恶化",
  repair_low: "跌破结构失效价", risk_veto: "风险否决" };
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const price = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percent = (value: number | null | undefined) => value == null ? "待齐" : ratio.format(value);
const decimal = (value: number | null | undefined) => value == null ? "待齐" : price.format(value);

export function RecoveryEpisodes({ result }: { result: RecoveryStudyDetail["result"] }) {
  return <Table aria-label="超跌修复事件" scrollLabel="修复事件横向滚动区">
    <TableCaption>{result.engine_version !== "market-recovery-v1"
      ? `${recoveryPhaseLabel("PH3")}从模拟成交日开始计算，至第三个交易日收盘核对价格反馈。`
      : `2、3 日反馈从${recoveryPhaseLabel("PH2")}当天收盘起算。下一开盘为计划时点，成交由回放核对。`}</TableCaption>
    <TableHeader><TableRow>{[...(Object.keys(recoveryPhases) as (keyof typeof recoveryPhases)[]).map(recoveryPhaseLabel), "ETF 与下一开盘", "反馈与失效"].map((name) =>
      <TableHead key={name}>{name}</TableHead>)}</TableRow></TableHeader>
    <TableBody>{[...result.episodes].reverse().map((episode) => {
      const signal = episode.signals.find(({ variant }) => variant === "full_confirmation");
      return <TableRow key={episode.origin}>
        <TableCell>{episode.origin}</TableCell>
        <TableCell>{episode.exhaustion_on ?? "—"}</TableCell>
        <TableCell>{episode.confirmation_on ?? "—"}</TableCell>
        <TableCell>{episode.continuation_on ?? "—"}</TableCell>
        <TableCell>{signal ? <>{signal.symbol ?? "无匹配 ETF"}
          {signal.earliest_open ? <span className="block text-muted-foreground">{formatChinaDateTime(signal.earliest_open)}</span> : " · 会话待齐"}
          {signal.geometry ? <div className="text-muted-foreground">
            <span className="block">ETF 入场上限 {decimal(signal.geometry.etf_maximum_entry)}</span>
            <span className="block">指数失效 {decimal(signal.geometry.stop)} · 修复参考 {decimal(signal.geometry.target)}</span>
            <span className="block">剩余空间 / 风险 {decimal(signal.geometry.reward_risk)}</span>
          </div> : null}</> : "—"}</TableCell>
        <TableCell><Badge variant={episode.state === "failed" ? "destructive" : "outline"}>{episodeStates[episode.state]}</Badge>
          {episode.feedback.map((item) => <span key={item.horizon} className="block">{item.horizon} 日
            {item.day ? ` · ${item.day}` : ""} · {item.continued == null ? "待齐" : item.continued ? "延续" : "未延续"} · 指数收益 {percent(item.index_return)}
          </span>)}
          {episode.failure_on ? <span className="block">{episode.failure_on} · {episode.failure_reasons.map((reason) => failures[reason] ?? reason).join("、")}</span> : null}
          {episode.timeline?.length ? <details className="mt-1"><summary className="cursor-pointer">阶段路径</summary>
            <ul className="pt-1">{episode.timeline.map((item) => <li key={`${item.day}-${item.phase}`}>{item.day} · {recoveryPhaseLabel(item.phase)}{recoveryTransitionReasons[item.reason] ? ` · ${recoveryTransitionReasons[item.reason]}` : ""}</li>)}</ul>
          </details> : null}
          {episode.residual_beta != null ? <span className="block text-muted-foreground">模型使用的市场 Beta {decimal(episode.residual_beta)} · 近三日残差 {percent(episode.residual3)}</span> : null}
          {episode.repair_low != null ? <span className="block text-muted-foreground">修复低点 {decimal(episode.repair_low)}</span> : null}
        </TableCell>
      </TableRow>;
    })}
    {!result.episodes.length ? <TableRow><TableCell colSpan={6}>观察期内没有识别到深回撤事件。</TableCell></TableRow> : null}</TableBody>
  </Table>;
}
