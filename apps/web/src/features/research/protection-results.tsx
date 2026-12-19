import { PagedItems } from "@/components/ui/paged-items";
import { ContentLayout } from "@/components/ui/content-layout";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCaption, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import type { ProtectionDetail } from "@/lib/api/protection-research";
import { formatChinaDateTime } from "@/lib/time";

import { protectionExitLabel, protectionStateLabel } from "./holding-labels";
import { dimensionLabels } from "./protection-plan";
import { ReentryForm } from "./protection-reentry";
import type { JudgmentAccess } from "./research-evidence";

const Chart = dynamic(() => import("./protection-chart").then((module) => module.ProtectionChart));

const codeLabels: Record<string, string> = {
  ...dimensionLabels, operating: "经营风险", liquidity: "流动性风险", systemic: "系统风险", portfolio: "组合风险",
  initial_risk_limit: "触及初始风险线", premise_invalid: "核心假设证伪", time_edge_weak: "时限及反馈失效",
  prior_atr_line_breach: "跌破上一期 ATR 保护线", positive: "改善", weak: "转弱", broken: "破坏", unknown: "待核对",
  closed: "已清仓", exit_blocked: "退出受阻", holding: "仍持有", pending: "待执行", blocked: "撮合受阻",
  missing_path: "缺执行路径", missing_rules: "缺交易制度", missing_minute: "缺分钟盘口", corporate_action: "权益口径待核对",
  queue_unverified: "排队成交待核对",
};
const n = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 });
const p = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const fmt = (value: number | string | null | undefined) => value == null ? "—" : n.format(Number(value));
const pct = (value: number | string | null | undefined) => value == null ? "—" : p.format(Number(value));
const label = (code: string) => codeLabels[code] ?? code;
const stamp = (value: string | null | undefined) => value ? formatChinaDateTime(value) : "—";

function armLabel(arm: string, trails: ProtectionDetail["policy"]["trails"]) {
  const exits = (["X1", "X2", "X3", "X4"] as const).map(protectionExitLabel);
  if (arm === "survival") return exits[0];
  if (arm === "edge") return exits.slice(0, 2).join("＋");
  if (arm === "trend") return exits.slice(0, 3).join("＋");
  const sample = trails[Number(arm.replace("trail_", "")) - 1];
  return sample ? `${exits.join("＋")} · ${sample.activation_r}R 激活 · ${sample.atr_multiple} ATR` : `${arm} · 退出方案待核对`;
}



export function ProtectionResults({ study, access, onChange }: {
  study: ProtectionDetail; access: JudgmentAccess; onChange: () => void;
}) {
  const id = useId();
  const report = study.report!;
  const [caseId, setCaseId] = useState(report.cases[0]?.case_id ?? "");
  const [arm, setArm] = useState("trail_1");
  const [reenter, setReenter] = useState(false);
  const [tabular, setTabular] = useState(false);
  const row = report.cases.find((item) => item.case_id === caseId);
  const outcome = row?.outcomes.find((item) => item.arm === arm);
  const linked = study.reentries.find((item) => item.case_id === caseId && item.arm === arm);
  const trail = arm.startsWith("trail_") ? Number(arm.replace("trail_", "")) - 1 : -1;
  const firstProtect = row?.trace.find((point) => point.lines[trail]?.breach)?.day;
  return <section className="flex min-w-0 flex-col gap-4" aria-label="退出实验结果">
    <InlineGroup>
      <Badge variant="outline">{study.origin === "synthetic" ? "合成样本" : "项目来源样本"}</Badge>
      <span className="text-sm text-muted-foreground">原候选 {report.candidate_count} 项 · 已模拟入场 {report.entered} 项</span>
    </InlineGroup>
    <Table aria-label="退出机制比较">
      <TableCaption>组合按每个已入场事件预留同额资金，用逐日净值计算回撤和最差 5% 的日均收益。配对差以仅使用 {protectionExitLabel("X1")}退出的方案为基线。</TableCaption>
      <TableColumns columns={["方案", `规则触发 / ${protectionExitLabel("X1")}`, "已清仓 / 未结", "单事件净收益", "配对增量 / 样本",
        "MFE 捕获率 / 平均 PGR", "退出后恢复率 / 样本", "组合净收益", "组合最大回撤", "尾部日均收益", "净值覆盖"]} />
      <TableBody>{report.comparisons.map((item) => <TableRow key={item.arm}>
        <TableCell>{armLabel(item.arm, study.policy.trails)}</TableCell><TableCell>{item.early} / {item.x1}</TableCell>
        <TableCell>{item.closed} / {item.unresolved}</TableCell><TableCell>{pct(item.mean_net_return)}</TableCell>
        <TableCell>{pct(item.paired_delta)} / {item.paired}</TableCell><TableCell>{pct(item.capture)} / {pct(item.giveback)}</TableCell>
        <TableCell>{pct(item.recovery_rate)} / {item.recovery_covered}</TableCell><TableCell>{pct(item.portfolio.net_return)}</TableCell>
        <TableCell>{pct(item.portfolio.drawdown)}</TableCell><TableCell>{pct(item.portfolio.tail_loss)}</TableCell>
        <TableCell>{item.portfolio.covered_sessions} / {item.portfolio.sessions}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    <ContentLayout layout="pair" spacing="compact">
      <Field><FieldLabel htmlFor={`${id}-case`}>持有事件</FieldLabel>
        <Select value={caseId} onValueChange={(value) => { setCaseId(value); setReenter(false); }}>
          <SelectTrigger id={`${id}-case`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{report.cases.map((item) =>
            <SelectItem key={item.case_id} value={item.case_id}>{item.symbol} · {item.case_id}</SelectItem>)}</SelectGroup></SelectContent>
        </Select></Field>
      <Field><FieldLabel htmlFor={`${id}-arm`}>退出方案</FieldLabel>
        <Select value={arm} onValueChange={(value) => { setArm(value); setReenter(false); }}>
          <SelectTrigger id={`${id}-arm`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{report.comparisons.map((item) =>
            <SelectItem key={item.arm} value={item.arm}>{armLabel(item.arm, study.policy.trails)}</SelectItem>)}</SelectGroup></SelectContent>
        </Select></Field>
    </ContentLayout>
    {row && outcome ? <>
      <dl className="grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
        {[
          ["固定初始风险距离（元）", fmt(row.risk_distance)],
          ["触发规则", outcome.trigger ? `${protectionExitLabel(outcome.trigger.code)} · ${outcome.trigger.day}` : "持有上限或等待后续"],
          ["计划退出", stamp(outcome.execution.scheduled_exit_at)],
          ["实际模拟退出", stamp(outcome.execution.exit_at)],
          ["成交价（元） / 毛益（R）", `${fmt(outcome.execution.exit_price)} / ${fmt(outcome.gross_r)}`],
          ["执行状态 / 剩余份额", `${label(outcome.execution.status)} / ${outcome.execution.remaining}`],
          ["退出价的 PGR / 普通回撤", `${pct(outcome.giveback)} / ${pct(outcome.price_drawdown)}`],
          ["退出后的趋势恢复", outcome.recovered == null ? "暂无完整观察" : outcome.recovered ? "恢复至先前峰值" : "观察期内未恢复"],
        ].map(([key, value]) => <div key={key}><dt className="text-muted-foreground">{key}</dt><dd className="tabular-nums">{value}</dd></div>)}
      </dl>
      {outcome.trigger ? <p className="text-sm text-muted-foreground">触发依据 {outcome.trigger.reasons.map(label).join("、")}</p> : null}
      {row.trace.length ? <>
        <h4 className="font-medium">参考持有路径</h4>
        <p className="text-sm text-muted-foreground">走势展示固定上限内的研究行情。退出后价格只用于比较和恢复观察。</p>
        <Chart points={row.trace.map((point) => ({
          label: point.day, price: point.close, line: point.lines[trail]?.previous ?? null,
          trigger: firstProtect === point.day && trail >= 0,
        }))} />
        <Button type="button" variant="outline" size="sm" className="w-fit" aria-expanded={tabular}
          onClick={() => setTabular((value) => !value)}>{tabular ? "收起逐日证据" : "核对逐日状态与证据"}</Button>
        {tabular ? <PagedItems items={row.trace} label="逐日持有状态">{(visible) => (
          <Table aria-label="逐日持有状态和保护线">
            <TableColumns columns={["会话", "状态", "收盘 / 峰值", "ATR", "当期 / 下期保护线", "PGR / 普通回撤", "六维证据"]} />
            <TableBody>{visible.map((point) => <TableRow key={point.day}>
              <TableCell>{point.day}</TableCell><TableCell>{protectionStateLabel(point.state)}</TableCell>
              <TableCell>{point.price_continuous ? `${fmt(point.close)} / ${fmt(point.peak)}` : "权益口径中断"}</TableCell><TableCell>{fmt(point.atr)}</TableCell>
              <TableCell>{fmt(point.lines[trail]?.previous)} / {fmt(point.lines[trail]?.next_line)}</TableCell>
              <TableCell>{pct(point.giveback)} / {pct(point.price_drawdown)}</TableCell>
              <TableCell className="whitespace-normal">
                {Object.entries(point.dims).map(([key, status]) => `${label(key)} ${label(status)}`).join(" · ") || "待核对"}
                {point.evidence_id ? <span className="block"><Link className="underline underline-offset-4"
                  href={`/research/projects/${access.id}?evidence=${point.evidence_id}#evidence`}>核对事实</Link></span> : null}
              </TableCell>
            </TableRow>)}</TableBody>
          </Table>
        )}</PagedItems> : null}
      </> : null}
      {linked ? <section className="flex flex-col gap-2 text-sm" aria-label="重新参与记录">
        <h4 className="font-medium">已登记独立重新确认</h4>
        <p>{linked.pattern === "breakout" ? "原趋势重新突破" : "强势回踩修复"} · 确认于 {stamp(linked.confirmed_at)}</p>
        <p className="whitespace-pre-wrap">{linked.rationale}</p>
        <p>模拟成交 {stamp(linked.filled_at)} · 入场费用 {fmt(linked.fee)} 元 · 价格差 {fmt(linked.price_difference_cost)} 元 · 合计 {fmt(linked.total_entry_cost)} 元</p>
        {!linked.source_available ? <p className="text-muted-foreground">重新参与来源当前不可用。</p> : null}
      </section> : outcome.execution.status === "closed" && outcome.execution.exit_at ? <ContentLayout spacing="tight">
        <p className="text-sm text-muted-foreground">已清仓，可在观察池等待新的独立确认。</p>
        {access.canManage ? <Button type="button" size="sm" variant="outline" className="w-fit" aria-expanded={reenter}
          onClick={() => setReenter((value) => !value)}>{reenter ? "收起登记" : "关联新的重新确认"}</Button> : null}
        {reenter ? <ReentryForm key={`${caseId}/${arm}`} access={access} holding={study.holding_id} study={study.id}
          symbol={row.symbol} caseId={caseId} arm={arm} oldExit={outcome.execution.exit_at}
          onSaved={() => { setReenter(false); onChange(); }} /> : null}
      </ContentLayout> : <p className="text-sm text-muted-foreground">待实际清仓后可登记重新参与。</p>}
    </> : null}
  </section>;
}
