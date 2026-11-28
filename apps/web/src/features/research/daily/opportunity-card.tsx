"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { revenueLabels } from "@/features/strategies/strategy-evidence-labels";
import { readOpportunity, type Opportunity } from "@/lib/api/research-opportunities";
import { formatChinaDateTime } from "@/lib/time";

import { checkLabels, marketNames, opportunityStates, percent, type DailyAccess } from "./opportunity-labels";

const OpportunityDispositionForm = dynamic(() => import("./opportunity-disposition")
  .then((module) => module.OpportunityDispositionForm), { loading: () => <LoadingState>正在打开处置表</LoadingState> });

const checkStates = { passed: "通过", pending: "待核实", blocked: "阻断" } as const;
const healthNames = { insufficient: "样本不足", normal: "正常", watch: "加密监测", pause: "暂停", review: "复核" } as const;
const outcomeNames = { entry: "已模拟入场", closed: "已完整模拟退出", unavailable: "等待可核验回放" } as const;
const sourceStates = { available: "来源可用", unverified: "来源待核对", unavailable: "来源不可用", withdrawn: "来源已撤回" } as const;
const proofKinds = { fact: "事实", inference: "推论", opinion: "观点", question: "待验证问题" } as const;
const riskUnits = (value: number | null) => value == null ? "—" : `${value.toLocaleString("zh-CN", { maximumFractionDigits: 2 })} R`;

export function OpportunityCard({ identifier, access, onChanged, onOpen }: {
  identifier: string; access: DailyAccess; onChanged: () => void; onOpen: (id: string) => void;
}) {
  const [before, setBefore] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const client = useQueryClient();
  const key = ["research-opportunity", access.owner, identifier];
  const query = useQuery({
    queryKey: [...key, before],
    queryFn: ({ signal }) => readOpportunity(access.token, identifier, before, signal),
    staleTime: 0, retry: false,
  });
  if (query.isPending) return <LoadingState>正在核对证据与处置历史</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  const card = query.data;
  const source = card.original;
  const project = `/research/projects/${source.project_id}`;
  return <div className="flex min-w-0 flex-col gap-5">
    <section className="space-y-3" aria-labelledby="daily-card-title">
      <div className="flex flex-wrap items-center gap-2">
        <h3 id="daily-card-title" className="break-words text-base font-semibold">{source.headline}</h3>
        <Badge variant="secondary">{opportunityStates[card.state]}</Badge>
        {card.qualified_for_research && <Badge variant="outline">可继续人工研究</Badge>}
      </div>
      <p className="text-sm text-muted-foreground">{source.instrument_name} · {source.symbol} · {formatChinaDateTime(source.observed_at)} 登记</p>
      <dl className="grid min-w-0 gap-3 sm:grid-cols-2">
        <Detail label="主策略与盈利机制">{source.primary} · {revenueLabels[source.revenue_source]}</Detail>
        <Detail label="辅助研究标签">{source.auxiliary?.join("、") || "未登记"}</Detail>
        <Detail label="发现时市场环境">{source.observed_market.environment
          ? `${source.observed_market.environment} · ${marketNames[source.observed_market.environment]}` : "待确认"}</Detail>
        <Detail label="原始假设">
          <Link className="underline underline-offset-4" href={`${project}?hypothesis=${source.hypothesis_id}#hypotheses`}>
            {source.hypothesis_title} · 第 {source.hypothesis_version} 版
          </Link>
        </Detail>
        <Detail label="盈利假设">{source.thesis}</Detail>
        <Detail label="反方观点">{source.counterargument}</Detail>
        <Detail label="右侧确认规则">{source.confirmation_rule}</Detail>
        <Detail label="失败条件与风险参考价">{source.falsification} · {source.risk_price} 元</Detail>
        <Detail label="初期反馈与持有窗口">{source.feedback_sessions} / {source.holding_sessions} 个交易日</Detail>
        <Detail label="退出规则">{source.exit_rule}</Detail>
        {source.planned_protection_arm && <Detail label="预注册保护分支">{source.planned_protection_arm}</Detail>}
      </dl>
      {source.predecessor_id && <Button type="button" variant="outline" size="sm"
        onClick={() => onOpen(source.predecessor_id!)}>查看本项目上一张已结束的证据卡</Button>}
    </section>
    <section className="space-y-2" aria-labelledby="daily-check-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="daily-check-heading" className="text-sm font-semibold">机会准入审核</h3>
        <p className="text-sm tabular-nums text-muted-foreground">{card.checks.filter((item) => item.status === "passed").length}/{card.checks.length} 通过</p>
      </div>
      <CheckTable items={card.checks} />
      <Proofs project={project} links={card.links} records={card.proofs} />
      {card.state === "review" && card.paper_allowed && <p className="text-sm text-muted-foreground">当前证据允许登记纸面跟踪。</p>}
      {card.edge && <div className="rounded-md border p-3">
        <h4 className="text-sm font-medium">{card.edge.title}</h4>
        <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Detail label="匹配／有效样本">{card.edge.sample_count} / {card.edge.effective_samples.toLocaleString("zh-CN", { maximumFractionDigits: 1 })}</Detail>
          <Detail label="净收益期望">{percent(card.edge.net_expectancy)}</Detail>
          <Detail label="尾部损失">{percent(card.edge.tail_loss)}</Detail>
          <Detail label="优势健康度">{card.edge.health ? healthNames[card.edge.health] : "待估计"}</Detail>
        </dl>
      </div>}
      {card.paper_result && <div className="rounded-md border p-3">
        <h4 className="text-sm font-medium">{outcomeNames[card.paper_result.status]}</h4>
        {card.paper_result.filled_at && <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Detail label="模拟入场">{formatChinaDateTime(card.paper_result.filled_at)}</Detail>
          <Detail label="成交数量／剩余">{card.paper_result.quantity} / {card.paper_result.remaining ?? "—"}</Detail>
          <Detail label="模拟退出">{formatChinaDateTime(card.paper_result.exited_at)}</Detail>
          <Detail label="成本后收益">{percent(card.paper_result.net_return)}</Detail>
        </dl>}
        {card.paper_result.feedback && <dl className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Detail label="初期反馈窗口">{card.paper_result.feedback.sessions} 个交易日</Detail>
          <Detail label="已覆盖会话">{card.paper_result.feedback.ranges_observed}</Detail>
          <Detail label="最大有利变动">{riskUnits(card.paper_result.feedback.mfe_r)}</Detail>
          <Detail label="最大不利变动">{riskUnits(card.paper_result.feedback.mae_r)}</Detail>
        </dl>}
      </div>}
    </section>
    {card.can_manage && card.state !== "reviewed" && <section className="space-y-3" aria-label="机会处置">
      <Button type="button" variant="outline" onClick={() => setEditing(!editing)} aria-expanded={editing}>
        {editing ? "关闭处置表" : "登记处置"}
      </Button>
      {editing && <OpportunityDispositionForm key={card.revision} card={card} access={access} onSaved={(updated) => {
        client.setQueryData([...key, null], updated);
        void client.invalidateQueries({ queryKey: key });
        setBefore(null);
        setEditing(false);
        onChanged();
      }} />}
    </section>}
    <section className="space-y-2" aria-labelledby="daily-history-heading">
      <h3 id="daily-history-heading" className="text-sm font-semibold">处置历史</h3>
      <ul className="divide-y rounded-md border">
        {card.history.map((event) => <li key={event.revision} className="p-3">
          <details>
            <summary className="cursor-pointer text-sm font-medium">
              第 {event.revision} 条 · {opportunityStates[event.target]} · {formatChinaDateTime(event.recorded_at)}
            </summary>
            <p className="my-2 whitespace-pre-wrap break-words text-sm">{event.reason}</p>
            <CheckTable items={event.checks} />
            <Proofs project={project} links={event.links} records={event.proofs} />
          </details>
        </li>)}
      </ul>
      {(before || card.next_before) && <div className="flex flex-wrap gap-2">
        <Button type="button" variant="outline" size="sm" disabled={!before} onClick={() => setBefore(null)}>最新处置</Button>
        <Button type="button" variant="outline" size="sm" disabled={!card.next_before} onClick={() => setBefore(card.next_before)}>较早处置</Button>
      </div>}
    </section>
  </div>;
}

function Detail({ label, children }: { label: string; children: React.ReactNode }) {
  return <div className="min-w-0 text-sm"><dt className="text-muted-foreground">{label}</dt>
    <dd className="whitespace-pre-wrap break-words tabular-nums">{children}</dd></div>;
}

function Proofs({ project, records = [], links }: {
  project: string; records?: Opportunity["proofs"]; links: Opportunity["links"];
}) {
  const conclusions = [
    [links.return_conclusion_id, "历史收益结论"], [links.human_risk_conclusion_id, "人工风险结论"],
    [links.attribution_conclusion_id, "归因结论"],
  ].filter(([id]) => id);
  return <>
    {!!records.length && <ul aria-label="已关联项目证据" className="divide-y rounded-md border">
      {records.map((proof) => <li key={proof.id} className="space-y-1 p-3 text-sm">
        <Link className="font-medium underline underline-offset-4" href={`${project}?evidence=${proof.id}#evidence`}>{proof.title}</Link>
        <p className="whitespace-pre-wrap break-words">{proof.statement}</p>
        <p className="text-xs text-muted-foreground">
          {proofKinds[proof.category]} · {proof.direction === "support" ? "支持" : "反方"} · {sourceStates[proof.source_state]} · {formatChinaDateTime(proof.known_at)} 可得
        </p>
      </li>)}
    </ul>}
    {!!conclusions.length && <div className="flex flex-wrap gap-x-3 gap-y-1">
      {conclusions.map(([id, label]) => <Link key={id} className="text-sm underline underline-offset-4"
        href={`${project}?conclusion=${id}#conclusions`}>{label}</Link>)}
    </div>}
  </>;
}

function CheckTable({ items }: { items: Opportunity["checks"] }) {
  return <Table aria-label="证据审核明细">
    <TableHeader><TableRow><TableHead>核对事项</TableHead><TableHead>状态</TableHead><TableHead>依据</TableHead></TableRow></TableHeader>
    <TableBody>{items.map((item) => <TableRow key={item.code}>
      <TableCell>{checkLabels[item.code]}</TableCell>
      <TableCell><Badge variant={item.status === "blocked" ? "destructive" : item.status === "passed" ? "secondary" : "outline"}>
        {checkStates[item.status]}
      </Badge></TableCell>
      <TableCell className="max-w-sm whitespace-normal text-muted-foreground">{item.reason}</TableCell>
    </TableRow>)}</TableBody>
  </Table>;
}
