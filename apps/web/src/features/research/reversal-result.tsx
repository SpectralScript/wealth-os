import { useStockLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";
import { useId, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import type { ReversalStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { eventKinds } from "./reversal-plan-fields";

const format = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const fraction = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
export const reversalPct = (value: string | number | null | undefined) => value == null ? "待齐" : format.format(Number(value));
const decimal = (value: number | null | undefined) => value == null ? "待齐" : fraction.format(value);
const windows = { day_10: "10 日", day_1: "1 日", day_5: "5 日", skip_1: "10 日，跳过最近一日" };
export const reversalStatuses = { candidate: "研究候选", pending: "等待确认", blocked: "暂停准入", insufficient: "资料待齐", no_signal: "未进入尾部", expired: "确认窗已结束" };
export const reversalGates: Record<string, string> = { systemic: "系统性风险", eligible: "股票池资格", sector: "行业稳定性",
  value_veto: "持续价值风险", breakout: "突破此前 3 日高点", residual_improving: "短期残差转强", event_review: "事前事件审核", listing_history: "上市交易日数",
  liquidity: "20 日成交额中位数", float_value: "流通市值", sell_pressure: "极端卖压",
  environment: "市场与行业环境", negative_residual: "异常残差", exhaustion: "卖压衰竭",
  short_residual: "两日残差转正", space: "剩余空间", price_basis: "复权与原价映射" };

export function ReversalCandidates({ result, confirmationComplete }: {
  result: ReversalStudyDetail["result"]; confirmationComplete?: boolean;
}) {
  const [window, setWindow] = useState("day_10");
  const id = useId();
  return <ContentLayout spacing="tight">
    <Field><FieldLabel htmlFor={id}>形成窗</FieldLabel>
      <Select value={window} onValueChange={setWindow}><SelectTrigger id={id} className="sm:max-w-xs"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>{Object.entries(windows).map(([key, label]) => <SelectItem key={key} value={key}>{label}</SelectItem>)}</SelectGroup></SelectContent>
      </Select>
    </Field>
    <PagedItems items={result.stocks} label="残差反转候选">{(visible) => (
      <Table aria-label="残差反转候选">
        <TableCaption>尾部排名以形成日母集为准。RR 是标准化的负残差，右侧确认后的下一开盘供模拟执行。</TableCaption>
        <TableColumns columns={["证券", "跌幅 / 残差名次", "RR / 累计残差", "收盘 / 此前高点", "确认与证据"]} />
        <TableBody>{visible.map((row) => {
          const score = row.scores[window];
          const variant = window === "day_10" ? "full" : window;
          const signal = row.signals.find((item) => item.variant === variant);
          const state = row.state === "blocked" ? "blocked" : signal ? "candidate"
            : row.decisions[variant] == null ? "insufficient" : !score?.residual_tail ? "no_signal"
              : confirmationComplete ? "expired" : "pending";
          return <TableRow key={row.symbol}>
            <TableCell>{row.name}<span className="block text-muted-foreground">{row.symbol} · {row.sector}</span></TableCell>
            <TableCell className="tabular-nums">{score ? `${score.raw_rank} / ${score.residual_rank}（共 ${score.universe} 只）` : "待齐"}
              {score?.residual_tail ? <span className="block text-muted-foreground">进入残差尾部</span> : null}
            </TableCell>
            <TableCell className="tabular-nums">{decimal(score?.rr)} / {reversalPct(score?.cumulative_residual)}
              {row.model ? <details><summary className="cursor-pointer">模型诊断</summary>
                <span className="block">估计 {row.model.observations} 日 · 残差波动 {reversalPct(row.model.residual_sigma)}</span>
                <span className="block">市场 β {decimal(row.model.market_beta)} · 行业 β {decimal(row.model.industry_beta)}</span>
              </details> : null}
            </TableCell>
            <TableCell className="tabular-nums">{decimal(row.close)} / {decimal(row.previous_high3)}
              <span className="block text-muted-foreground">当日 / 前日残差 {reversalPct(row.residual_today)} / {reversalPct(row.residual_previous)}</span>
              <span className="block text-muted-foreground">行业 5 / 20 日 {reversalPct(row.sector_return5)} / {reversalPct(row.sector_return20)}</span>
            </TableCell>
            <TableCell><Badge variant={state === "blocked" ? "destructive" : "outline"}>{reversalStatuses[state]}</Badge>
              {Object.entries(row.gates).filter(([, value]) => value !== true).map(([key, value]) =>
                <span key={key} className="block text-muted-foreground">{reversalGates[key] ?? key} · {value == null ? "待核对" : "未通过"}</span>)}
              {signal ? <span className="block">确认 {formatChinaDateTime(signal.at)}<br />
                {signal.earliest_open ? `计划开盘 ${formatChinaDateTime(signal.earliest_open)}` : "待登记交易会话"}
                {signal.event_id ? <><br />事件 {signal.event_id} · 证据可知 {formatChinaDateTime(signal.event_known_at)}</> : null}
              </span> : null}
            </TableCell>
          </TableRow>;
        })}</TableBody>
      </Table>
    )}</PagedItems>
  </ContentLayout>;
}

export function ReversalTimeline({ events, projectId }: { events: NonNullable<ReversalStudyDetail["plan"]["events"]>; projectId: string }) {
  const stockLabel = useStockLabel();
  return <Table aria-label="事件与事前判断">
    <TableColumns columns={["事件 / 证券", "发生 / 可知", "事件性质", "影响判断与来源"]} />
    <TableBody>{[...events].sort((a, b) => Date.parse(a.known_at) - Date.parse(b.known_at)).map((row) =>
      <TableRow key={`${row.event_id}-${row.known_at}`}>
        <TableCell>{row.event_id}<span className="block text-muted-foreground">{stockLabel(row.symbol)}</span></TableCell>
        <TableCell>{formatChinaDateTime(row.occurred_at)}<span className="block">{formatChinaDateTime(row.known_at)}</span></TableCell>
        <TableCell>{eventKinds[row.kind]}<span className="block text-muted-foreground">{row.verified ? "已核实" : "待核实"}</span></TableCell>
        <TableCell className="whitespace-normal break-words"><span>{row.rationale}</span>
          {row.impact_sessions != null ? <span className="block text-muted-foreground">预计影响 {row.impact_sessions} 个交易日</span> : null}
          <Link className="underline underline-offset-4" href={`/research/projects/${projectId}?evidence=${row.evidence_id}#evidence`}>核对来源</Link>
        </TableCell>
      </TableRow>)}
      {!events.length ? <TableRow><TableCell colSpan={4}>暂无事件时间线。</TableCell></TableRow> : null}
    </TableBody>
  </Table>;
}
