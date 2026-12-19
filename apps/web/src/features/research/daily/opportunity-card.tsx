"use client";

import { ReviewButton } from "@/features/signals/review-button";
import { todayChinaIsoDate } from "@/lib/time";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { revenueLabels } from "@/features/strategies/strategy-evidence-labels";
import { marketV5Label } from "@/features/market/market-mechanisms";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { readOpportunity, type Opportunity } from "@/lib/api/research-opportunities";
import { formatChinaDateTime } from "@/lib/time";

import { checkLabels, opportunityStates, percent, type DailyAccess } from "./opportunity-labels";

const OpportunityDispositionForm = dynamic(() => import("./opportunity-disposition")
  .then((module) => module.OpportunityDispositionForm), { loading: () => <LoadingState>正在打开机会更新表</LoadingState> });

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
  if (query.isPending) return <LoadingState>正在读取证据和处理记录</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  const card = query.data;
  const source = card.original;
  const decision = new URLSearchParams({ opportunity: card.id });
  if (card.links.risk) {
    decision.set("portfolio", card.links.risk.portfolio_id);
    decision.set("account", card.links.risk.account_id);
  }
  const project = `/research/projects/${source.project_id}`;
  return <ContentLayout spacing="roomy">
    <section className="flex flex-col gap-3" aria-labelledby="daily-card-title">
      <InlineGroup>
        <h3 id="daily-card-title" className="break-words text-base font-semibold">{source.headline}</h3>
        <Badge variant="secondary">{opportunityStates[card.state]}</Badge>
        {source.observed_at && <ReviewButton symbol={source.symbol} name={source.instrument_name}
          event={{day:todayChinaIsoDate(new Date(source.observed_at)),label:"研究登记",reason:source.headline}}/>}
        <Button asChild size="sm" variant="outline">
          <Link href={`/decisions/records?${decision}`}>在决策中引用</Link>
        </Button>
        <Button asChild size="sm" variant="outline">
          <Link href={"/strategies/signals?symbol="+encodeURIComponent(card.symbol)}>核对同标的计划</Link>
        </Button>
        {card.qualified_for_research && <Badge variant="outline">可继续人工研究</Badge>}
      </InlineGroup>
      <p className="text-sm text-muted-foreground">{source.instrument_name} · {source.symbol} · {formatChinaDateTime(source.observed_at)} 登记</p>
      <FactGrid columns={2} className="gap-3">
        <Fact label="主策略与盈利机制">{strategyLabel(source.primary)} · {revenueLabels[source.revenue_source]}</Fact>
        <Fact label="辅助研究标签">{source.auxiliary?.map((code) => strategyLabel(code)).join("、") || "未登记"}</Fact>
        <Fact label="发现时市场环境">{source.observed_market.environment
          ? marketV5Label(source.observed_market.environment) : "待确认"}</Fact>
        <Fact label="原始假设">
          <Link className="underline underline-offset-4" href={`${project}?hypothesis=${source.hypothesis_id}#hypotheses`}>
            {source.hypothesis_title} · 第 {source.hypothesis_version} 版
          </Link>
        </Fact>
        <Fact label="盈利假设">{source.thesis}</Fact>
        <Fact label="反方观点">{source.counterargument}</Fact>
        <Fact label="右侧确认规则">{source.confirmation_rule}</Fact>
        <Fact label="失败条件与风险参考价">{source.falsification} · {source.risk_price} 元</Fact>
        <Fact label="初期反馈与持有窗口">{source.feedback_sessions} / {source.holding_sessions} 个交易日</Fact>
        <Fact label="退出规则">{source.exit_rule}</Fact>
        {source.planned_protection_arm && <Fact label="预注册保护分支">{source.planned_protection_arm}</Fact>}
      </FactGrid>
      {source.predecessor_id && <Button type="button" variant="outline" size="sm"
        onClick={() => onOpen(source.predecessor_id!)}>查看本项目上一张已结束的证据卡</Button>}
    </section>
    <section className="flex flex-col gap-2" aria-labelledby="daily-check-heading">
      <InlineGroup justify="between">
        <h3 id="daily-check-heading" className="text-sm font-semibold">研究机会审核</h3>
        <p className="text-sm tabular-nums text-muted-foreground">{card.checks.filter((item) => item.status === "passed").length}/{card.checks.length} 通过</p>
      </InlineGroup>
      <CheckTable items={card.checks} />
      <Proofs project={project} links={card.links} records={card.proofs} />
      {card.state === "review" && card.paper_allowed && <p className="text-sm text-muted-foreground">当前证据允许登记纸面跟踪。</p>}
      {card.edge && <div className="rounded-md border p-3">
        <h4 className="text-sm font-medium">{card.edge.title}</h4>
        <FactGrid columns={4} className="mt-2 gap-2">
          <Fact label="匹配／有效样本">{card.edge.sample_count} / {card.edge.effective_samples.toLocaleString("zh-CN", { maximumFractionDigits: 1 })}</Fact>
          <Fact label="净收益期望">{percent(card.edge.net_expectancy)}</Fact>
          <Fact label="尾部损失">{percent(card.edge.tail_loss)}</Fact>
          <Fact label="优势健康度">{card.edge.health ? healthNames[card.edge.health] : "待估计"}</Fact>
        </FactGrid>
      </div>}
      {card.paper_result && <div className="rounded-md border p-3">
        <h4 className="text-sm font-medium">{outcomeNames[card.paper_result.status]}</h4>
        {card.paper_result.filled_at && <FactGrid columns={4} className="mt-2 gap-2">
          <Fact label="模拟入场">{formatChinaDateTime(card.paper_result.filled_at)}</Fact>
          <Fact label="成交数量／剩余">{card.paper_result.quantity} / {card.paper_result.remaining ?? "—"}</Fact>
          <Fact label="模拟退出">{formatChinaDateTime(card.paper_result.exited_at)}</Fact>
          <Fact label="成本后收益">{percent(card.paper_result.net_return)}</Fact>
        </FactGrid>}
        {card.paper_result.feedback && <FactGrid columns={4} className="mt-2 gap-2">
          <Fact label="初期反馈窗口">{card.paper_result.feedback.sessions} 个交易日</Fact>
          <Fact label="已覆盖会话">{card.paper_result.feedback.ranges_observed}</Fact>
          <Fact label="最大有利变动">{riskUnits(card.paper_result.feedback.mfe_r)}</Fact>
          <Fact label="最大不利变动">{riskUnits(card.paper_result.feedback.mae_r)}</Fact>
        </FactGrid>}
      </div>}
    </section>
    {card.can_manage && card.state !== "reviewed" && <section className="flex flex-col gap-3" aria-label="更新研究机会">
      <Button type="button" variant="outline" onClick={() => setEditing(!editing)} aria-expanded={editing}>
        {editing ? "关闭更新表" : "更新研究进展"}
      </Button>
      {editing && <OpportunityDispositionForm key={card.revision} card={card} access={access} onSaved={(updated) => {
        client.setQueryData([...key, null], updated);
        void client.invalidateQueries({ queryKey: key });
        setBefore(null);
        setEditing(false);
        onChanged();
      }} />}
    </section>}
    <section className="flex flex-col gap-2" aria-labelledby="daily-history-heading">
      <h3 id="daily-history-heading" className="text-sm font-semibold">处理记录</h3>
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
      {(before || card.next_before) && <InlineGroup align="stretch">
        <Button type="button" variant="outline" size="sm" disabled={!before} onClick={() => setBefore(null)}>较新的记录</Button>
        <Button type="button" variant="outline" size="sm" disabled={!card.next_before} onClick={() => setBefore(card.next_before)}>较早的记录</Button>
      </InlineGroup>}
    </section>
  </ContentLayout>;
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
      {records.map((proof) => <li key={proof.id} className="flex flex-col gap-1 p-3 text-sm">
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
    <TableColumns columns={["核对事项", "状态", "依据"]} />
    <TableBody>{items.map((item) => <TableRow key={item.code}>
      <TableCell>{checkLabels[item.code]}</TableCell>
      <TableCell><Badge variant={item.status === "blocked" ? "destructive" : item.status === "passed" ? "secondary" : "outline"}>
        {checkStates[item.status]}
      </Badge></TableCell>
      <TableCell className="max-w-sm whitespace-normal text-muted-foreground">{item.reason}</TableCell>
    </TableRow>)}</TableBody>
  </Table>;
}
