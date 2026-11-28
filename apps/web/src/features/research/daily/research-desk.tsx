"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { familyLabels } from "@/features/strategies/strategy-evidence-labels";
import { readOpportunityQueue, readResearchDesk, type ResearchDesk } from "@/lib/api/research-opportunities";
import { formatChinaDateTime } from "@/lib/time";

import { marketNames, opportunityStates, percent, routingExplanation, routingStatuses, type DailyAccess } from "./opportunity-labels";
import { ResearchRoutine } from "./research-routine";

const OpportunityDetail = dynamic(() => import("./opportunity-card").then((module) => module.OpportunityCard),
  { loading: () => <LoadingState>正在打开证据卡</LoadingState> });
const NewOpportunity = dynamic(() => import("./new-opportunity").then((module) => module.NewOpportunity),
  { loading: () => <LoadingState>正在打开登记表</LoadingState> });

export function ResearchDeskWorkspace({ project = "", opportunity = "" }: { project?: string; opportunity?: string }) {
  const { status, user, accessToken } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!user || !accessToken) return <LoginRequiredState>登录后查看本人日常研究及证据卡。</LoginRequiredState>;
  const owner = `${user.id}:${[...user.roles].sort().join(",")}`;
  return <Workspace key={`${owner}:${project}:${opportunity}`} project={project} initial={opportunity}
    access={{ token: accessToken, owner, canManage: user.roles.some((role) => role === "admin" || role === "researcher") }} />;
}

function Workspace({ access, project, initial }: { access: DailyAccess; project: string; initial: string }) {
  const client = useQueryClient();
  const [selected, setSelected] = useState(initial);
  const [creating, setCreating] = useState(false);
  const [filter, setFilter] = useState("all");
  const [cursor, setCursor] = useState("");
  const desk = useQuery({
    queryKey: ["research-desk", access.owner],
    queryFn: ({ signal }) => readResearchDesk(access.token, signal),
    staleTime: 15_000, retry: false,
    refetchInterval: (query) => query.state.data?.market.status === "loading" ? 6_000 : 45_000,
  });
  const queue = useQuery({
    queryKey: ["opportunity-queue", access.owner, project, filter, cursor],
    queryFn: ({ signal }) => readOpportunityQueue(access.token, project, filter === "all" ? "" : filter, cursor, signal),
    retry: false,
  });
  function updated() {
    void client.invalidateQueries({ queryKey: ["research-desk", access.owner] });
    void client.invalidateQueries({ queryKey: ["opportunity-queue", access.owner] });
  }
  return <PageStack>
    <PageHeader title="日常研究工作台" actionItems={[
      { href: "/quant/strategy-boards", label: "策略看板", variant: "outline" },
      { href: "/market/overview", label: "市场环境", variant: "outline" },
      { href: "/research/instruments", label: "证券对象", variant: "outline" },
      { href: "/research/training", label: "研究训练", variant: "outline" },
      { href: project ? `/research/projects/${project}` : "/research/projects", label: "研究项目", variant: "outline" },
    ]} />
    {desk.isPending && <LoadingState>正在核对市场和研究路由</LoadingState>}
    {desk.isError && <ApiErrorAlert error={desk.error} onRetry={() => void desk.refetch()} />}
    {desk.data && <>
      <MarketDecision desk={desk.data} />
      <ResearchRoutine access={access} desk={desk.data} />
    </>}
    <Card id="opportunity-queue" className="scroll-mt-24">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle asChild><h2>{project ? "本项目研究机会" : "研究机会"}</h2></CardTitle>
          {desk.data?.can_manage && <Button type="button" size="sm" onClick={() => setCreating(true)}>登记机会</Button>}
        </div>
        <CardDescription>查看原始假设、当前证据和历次处置。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <Field className="max-w-56">
          <FieldLabel htmlFor="daily-opportunity-state">按状态筛选</FieldLabel>
          <Select value={filter} onValueChange={(value) => { setFilter(value); setCursor(""); }}>
            <SelectTrigger id="daily-opportunity-state"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="all">全部状态</SelectItem>
              {Object.entries(opportunityStates).map(([code, label]) => <SelectItem key={code} value={code}>{label}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        {queue.isPending && <LoadingState>正在读取机会队列</LoadingState>}
        {queue.isError && <ApiErrorAlert error={queue.error} onRetry={() => void queue.refetch()} />}
        {queue.data?.items.length === 0 && <EmptyState title={filter === "all" ? "暂无机会记录" : "该状态暂无机会"}
          action={filter !== "all" ? <Button type="button" variant="outline" onClick={() => { setFilter("all"); setCursor(""); }}>查看全部状态</Button>
            : <Button asChild variant="outline"><Link href="/research/hypotheses">查看研究假设</Link></Button>}>
          {filter === "all" ? "有可追溯的假设时，再登记证据卡。" : "可切换状态，继续查看现有记录。"}
        </EmptyState>}
        {!!queue.data?.items.length && <Table aria-label="研究机会队列">
          <TableHeader><TableRow>
            <TableHead>机会</TableHead><TableHead>主策略</TableHead><TableHead>状态</TableHead><TableHead>最近处置</TableHead>
          </TableRow></TableHeader>
          <TableBody>{queue.data.items.map((row) => <TableRow key={row.id}>
            <TableCell><Button type="button" variant="link" className="h-auto p-0" onClick={() => setSelected(row.id)}>
              {row.headline}
            </Button><p className="text-sm text-muted-foreground">{row.symbol}</p></TableCell>
            <TableCell>{row.primary}</TableCell>
            <TableCell><Badge variant="secondary">{opportunityStates[row.state]}</Badge>
              {row.holds_paper_slot && row.state === "invalidated" && <span className="ml-2 text-xs text-muted-foreground">待核对退出</span>}
            </TableCell>
            <TableCell className="tabular-nums">{formatChinaDateTime(row.updated_at)}</TableCell>
          </TableRow>)}</TableBody>
        </Table>}
        {queue.data && (cursor || queue.data.next_cursor) && <Pager cursor={cursor}
          next={queue.data.next_cursor ?? null} onChange={setCursor} disabled={queue.isFetching} />}
      </CardContent>
    </Card>
    <Dialog open={creating} onOpenChange={setCreating}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader><DialogTitle>登记研究机会</DialogTitle>
          <DialogDescription>原始假设、主策略和失败条件会随证据卡保存。</DialogDescription></DialogHeader>
        {creating && desk.data && <NewOpportunity access={access} desk={desk.data} project={project}
          onSaved={(id) => { setCreating(false); setSelected(id); updated(); }} />}
      </DialogContent>
    </Dialog>
    <Dialog open={Boolean(selected)} onOpenChange={(open) => { if (!open) setSelected(""); }}>
      <DialogContent className="sm:max-w-3xl">
        <DialogHeader><DialogTitle>机会证据卡</DialogTitle><DialogDescription>原始记录、审核依据和处置历史</DialogDescription></DialogHeader>
        {selected && <OpportunityDetail key={selected} identifier={selected} access={access}
          onChanged={updated} onOpen={setSelected} />}
      </DialogContent>
    </Dialog>
  </PageStack>;
}

export function MarketDecision({ desk }: { desk: ResearchDesk }) {
  const market = desk.market;
  const leaders = market.leaders ?? [];
  const marketLabel = market.environment ? `${market.environment} · ${marketNames[market.environment]}` : "待确认";
  return <Card>
    <CardHeader>
      <div className="flex flex-wrap items-center gap-3">
        <CardTitle asChild><h2>{desk.decision === "cash" ? "现金观察" : "进入研究复核"}</h2></CardTitle>
        <Badge variant={market.blocker === "market_risk" ? "destructive" : "secondary"}>{marketLabel}</Badge>
      </div>
      <CardDescription>{routingExplanation[desk.reason]}</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-5 lg:grid-cols-[1.05fr_1fr]">
      <section className="flex min-w-0 flex-col gap-3" aria-label="收盘市场证据">
        <p className="text-sm text-muted-foreground">
          {market.trade_date ? `行情交易日 ${market.trade_date}` : "待取得可用行情"}
          {market.trade_date && market.status !== "ok" ? " · 正在更新或覆盖不足" : ""}
        </p>
        <dl className="grid gap-3 sm:grid-cols-3">
          <Fact label="20 日市场广度" value={percent(market.breadth20)} />
          <Fact label="强势行业留存率" value={percent(market.retention)} />
          <Fact label="行业收益离散度" value={`${percent(market.dispersion)}${market.dispersion_band === "high" ? " · 较高" : market.dispersion_band === "low" ? " · 较低" : ""}`} />
        </dl>
        <Table aria-label="领先行业">
          <TableHeader><TableRow><TableHead>行业</TableHead><TableHead className="text-right">20 日相对对数收益</TableHead></TableRow></TableHeader>
          <TableBody>{leaders.map((row) => <TableRow key={row.symbol}>
            <TableCell>{row.name}</TableCell><TableCell className="text-right tabular-nums">{percent(row.relative_log_return20)}</TableCell>
          </TableRow>)}
          {!leaders.length && <TableRow><TableCell colSpan={2}>暂无可核对的行业排序。</TableCell></TableRow>}</TableBody>
        </Table>
      </section>
      <section aria-label="每日策略研究路由">
        <Table aria-label="策略研究状态">
          <TableHeader><TableRow><TableHead>策略</TableHead><TableHead>当前处置</TableHead></TableRow></TableHeader>
          <TableBody>{desk.families.map((row) => <TableRow key={row.family}>
            <TableCell>{familyLabels[row.family]}</TableCell>
            <TableCell><Badge variant={row.status === "paused" ? "outline" : "secondary"}>{routingStatuses[row.status]}</Badge>
              {row.active_paper_count > 0 && <span className="ml-2 text-xs text-muted-foreground">{row.active_paper_count} 项跟踪</span>}
            </TableCell>
          </TableRow>)}</TableBody>
        </Table>
        <Button asChild variant="link" size="sm" className="mt-2 px-0"><Link href="/quant/routing">查看策略路由详情</Link></Button>
      </section>
    </CardContent>
  </Card>;
}

function Fact({ label, value }: { label: string; value: string }) {
  return <div><dt className="text-sm text-muted-foreground">{label}</dt><dd className="font-medium tabular-nums">{value}</dd></div>;
}
