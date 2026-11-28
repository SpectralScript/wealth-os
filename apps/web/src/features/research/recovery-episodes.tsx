import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { RecoveryStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

const episodeStates = { observing: "观察中", confirmed: "已确认", continued: "已延续", failed: "修复失效", expired: "观察到期", completed: "观察完成" };
const failures: Record<string, string> = { systemic_risk: "系统性风险", local_risk: "行业风险", review_reversed: "风险复核转差",
  repair_low_broken: "跌破修复低点", breadth_deteriorated: "广度重新恶化" };
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const price = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percent = (value: number | null | undefined) => value == null ? "待齐" : ratio.format(value);
const decimal = (value: number | null | undefined) => value == null ? "待齐" : price.format(value);

export function RecoveryEpisodes({ result }: { result: RecoveryStudyDetail["result"] }) {
  return <Table aria-label="超跌修复事件">
    <TableCaption>2、3 日反馈从 PH2 收盘起算。下一开盘为计划时点，成交由回放核对。</TableCaption>
    <TableHeader><TableRow>{["PH0 超跌", "PH1 衰竭", "PH2 确认", "PH3 延续", "ETF 与下一开盘", "反馈与失效"].map((name) =>
      <TableHead key={name}>{name}</TableHead>)}</TableRow></TableHeader>
    <TableBody>{[...result.episodes].reverse().map((episode) => {
      const signal = episode.signals.find(({ variant }) => variant === "full_confirmation");
      return <TableRow key={episode.origin}>
        <TableCell>{episode.origin}</TableCell>
        <TableCell>{episode.exhaustion_on ?? "—"}</TableCell>
        <TableCell>{episode.confirmation_on ?? "—"}</TableCell>
        <TableCell>{episode.continuation_on ?? "—"}</TableCell>
        <TableCell>{signal ? <>{signal.symbol ?? "无匹配 ETF"}
          {signal.earliest_open ? <span className="block text-muted-foreground">{formatChinaDateTime(signal.earliest_open)}</span> : " · 会话待齐"}</> : "—"}</TableCell>
        <TableCell><Badge variant={episode.state === "failed" ? "destructive" : "outline"}>{episodeStates[episode.state]}</Badge>
          {episode.feedback.map((item) => <span key={item.horizon} className="block">{item.horizon} 日
            {item.day ? ` · ${item.day}` : ""} · {item.continued == null ? "待齐" : item.continued ? "延续" : "未延续"} · 指数收益 {percent(item.index_return)}
          </span>)}
          {episode.failure_on ? <span className="block">{episode.failure_on} · {episode.failure_reasons.map((reason) => failures[reason] ?? reason).join("、")}</span> : null}
          {episode.repair_low != null ? <span className="block text-muted-foreground">修复低点 {decimal(episode.repair_low)}</span> : null}
        </TableCell>
      </TableRow>;
    })}
    {!result.episodes.length ? <TableRow><TableCell colSpan={6}>观察期内没有识别到深回撤事件。</TableCell></TableRow> : null}</TableBody>
  </Table>;
}
