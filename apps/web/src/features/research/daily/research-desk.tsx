"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { InlineGroup } from "@/components/layout/inline-group";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { WorkspacePage } from "@/components/layout/workspace-page";
import { WorkspaceGroup, WorkspaceSplit } from "@/components/layout/page-layout";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { SignedRankList } from "@/components/visualization/signed-rank-list";
import { ValueTrack } from "@/components/visualization/value-track";
import { useSession } from "@/features/auth/session-context";
import { familyLabels } from "@/features/strategies/strategy-evidence-labels";
import { MetricHistoryButton, type HistorySubject } from "@/features/metrics/metric-history";
import { marketV5Label } from "@/features/market/market-mechanisms";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { readOpportunityQueue, readResearchDesk, type ResearchDesk } from "@/lib/api/research-opportunities";
import { formatChinaDateTime } from "@/lib/time";

import { opportunityStates, percent, routingExplanation, routingStatuses, type DailyAccess } from "./opportunity-labels";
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
  const stockLabel = useStockLabel();
  const client = useQueryClient();
  const [selected, setSelected] = useState(initial);
  const [creating, setCreating] = useState(false);
  const [filter, setFilter] = useState("all");
  const [cursor, setCursor, cursorPath] = useCursorPager();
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
  return <WorkspacePage title="日常研究" description="查看当日市场、研究机会和历次处理记录。" actionItems={[
    { href: "/quant/strategy-boards", label: "打开策略看板" },
    { href: project ? `/research/projects/${project}` : "/research/projects", label: project ? "返回本项目" : "查看研究项目", variant: "outline" },
  ]}
  >
    {desk.isPending && <LoadingState>正在核对市场和研究路由</LoadingState>}
    {desk.isError && <ApiErrorAlert error={desk.error} onRetry={() => void desk.refetch()} />}
    <WorkspaceGroup aria-label="市场判断与研究机会">
      {desk.data && !project && <MarketDecision desk={desk.data} />}
      <Card id="opportunity-queue" className="scroll-mt-24">
        <CardHeader layout="toolbar">
          <div className="grid min-w-0 gap-1">
            <CardTitle asChild><h2>{project ? "本项目研究机会" : "研究机会"}</h2></CardTitle>
            <CardDescription>查看最初的假设、当前证据和历次处理记录。</CardDescription>
          </div>
          {desk.data?.can_manage && <Button type="button" size="sm" onClick={() => setCreating(true)}>登记机会</Button>}
        </CardHeader>
        <CardContent layout="stack">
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
          {!!queue.data?.items.length && <Table aria-label="研究机会队列" scrollLabel="滚动查看研究机会队列" density="compact">
            <TableColumns columns={["机会", "主策略", "状态", "最近更新"]} />
            <TableBody>{queue.data.items.map((row) => <TableRow key={row.id}>
              <TableCell><Button type="button" variant="link" className="h-auto p-0" onClick={() => setSelected(row.id)}>
                {row.headline}
              </Button><p className="text-sm text-muted-foreground">{stockLabel(row.symbol)}</p></TableCell>
              <TableCell>{strategyLabel(row.primary)}</TableCell>
              <TableCell><Badge variant="secondary">{opportunityStates[row.state]}</Badge>
                {row.holds_paper_slot && row.state === "invalidated" && <span className="ml-2 text-xs text-muted-foreground">待核对退出</span>}
              </TableCell>
              <TableCell className="tabular-nums">{formatChinaDateTime(row.updated_at)}</TableCell>
            </TableRow>)}</TableBody>
          </Table>}
          {queue.data && (cursor || queue.data.next_cursor) && <Pager label="研究机会" path={cursorPath}
            next={queue.data.next_cursor ?? null} onChange={setCursor} disabled={queue.isFetching} />}
        </CardContent>
      </Card>
      {desk.data && <>
        {project && <MarketDecision desk={desk.data} />}
        <ResearchRoutine access={access} desk={desk.data} />
      </>}
    </WorkspaceGroup>
    <Dialog open={creating} onOpenChange={setCreating}>
      <DialogContent size="form">
        <DialogHeader><DialogTitle>登记研究机会</DialogTitle>
          <DialogDescription>原始假设、主策略和失败条件会随证据卡保存。</DialogDescription></DialogHeader>
        {creating && desk.data && <NewOpportunity access={access} desk={desk.data} project={project}
          onSaved={(id) => { setCreating(false); setSelected(id); updated(); }} />}
      </DialogContent>
    </Dialog>
    <Dialog open={Boolean(selected)} onOpenChange={(open) => { if (!open) setSelected(""); }}>
      <DialogContent size="wide">
        <DialogHeader><DialogTitle>机会证据卡</DialogTitle><DialogDescription>机会记录、审核依据和处理记录</DialogDescription></DialogHeader>
        {selected && <OpportunityDetail key={selected} identifier={selected} access={access}
          onChanged={updated} onOpen={setSelected} />}
      </DialogContent>
    </Dialog>
  </WorkspacePage>;
}

export function MarketDecision({ desk }: { desk: ResearchDesk }) {
  const market = desk.market;
  const leaders = market.leaders ?? [];
  const marketLabel = marketV5Label(market.environment);
  const marketHistory: HistorySubject = { scope: "market", symbol: "all", name: "A 股市场", asOf: market.trade_date ?? undefined };
  const rotationHistory: HistorySubject = { ...marketHistory, scope: "rotation", name: "申万一级行业轮动" };
  return <Card>
    <CardHeader>
      <InlineGroup spacing="default">
        <CardTitle asChild><h2>{desk.decision === "cash" ? "现金观察" : "进入研究复核"}</h2></CardTitle>
        <Badge variant={market.blocker === "market_risk" ? "destructive" : "secondary"}>{marketLabel}</Badge>
      </InlineGroup>
      <CardDescription>{routingExplanation[desk.reason]}</CardDescription>
    </CardHeader>
    <WorkspaceSplit asChild columns="balanced"><CardContent>
      <section className="flex min-w-0 flex-col gap-3" aria-label="收盘市场证据">
        <p className="text-sm text-muted-foreground">
          {market.trade_date ? `行情交易日 ${market.trade_date}` : "待取得可用行情"}
          {market.trade_date && market.status !== "ok" ? " · 正在更新或覆盖不足" : ""}
        </p>
        <FactGrid columns={3} className="gap-3">
          <Fact label="20 日市场广度" value={<>
            <MetricHistoryButton subject={marketHistory} metric={{ key: "breadth20", label: "20 日市场广度", unit: "percent" }}>{percent(market.breadth20)}</MetricHistoryButton>
            <ValueTrack value={market.breadth20} className="mt-1" />
          </>} />
          <Fact label="强势行业留存率" value={<>
            <MetricHistoryButton subject={rotationHistory} metric={{ key: "retention", label: "强势行业留存率", unit: "percent" }}>{percent(market.retention)}</MetricHistoryButton>
            <ValueTrack value={market.retention} className="mt-1" />
          </>} />
          <Fact label="行业收益离散度" value={<MetricHistoryButton subject={rotationHistory} metric={{ key: "dispersion", label: "行业收益离散度", unit: "percent" }}>{percent(market.dispersion)}{market.dispersion_band === "high" ? " · 较高" : market.dispersion_band === "low" ? " · 较低" : ""}</MetricHistoryButton>} />
        </FactGrid>
        <div className="border-t pt-3">
          <h3 className="text-sm font-semibold">领先行业</h3>
          <p className="text-xs text-muted-foreground">20 日较中证全指的对数收益</p>
          {leaders.length ? <SignedRankList label="领先行业 20 日相对对数收益" items={leaders.map((row) => ({
            id: row.symbol, name: row.name, value: row.relative_log_return20,
            display: <MetricHistoryButton subject={{ ...marketHistory, scope: "sector", symbol: row.symbol, name: row.name }}
              metric={{ key: "relativeLog20", label: "20 日行业相对中证全指对数收益", unit: "percent" }}>
              {percent(row.relative_log_return20)}
            </MetricHistoryButton>,
          }))} /> : <EmptyState title="暂无可核对的行业排序" />}
        </div>
      </section>
      <section aria-label="当日策略路由">
        <Table aria-label="策略研究状态">
          <TableColumns columns={["策略", "研究状态"]} />
          <TableBody>{desk.families.map((row) => <TableRow key={row.family}>
            <TableCell>{familyLabels[row.family]}</TableCell>
            <TableCell><Badge variant={row.status === "paused" ? "outline" : "secondary"}>{routingStatuses[row.status]}</Badge>
              {row.active_paper_count > 0 && <span className="ml-2 text-xs text-muted-foreground">{row.active_paper_count} 项跟踪</span>}
            </TableCell>
          </TableRow>)}</TableBody>
        </Table>
        <Button asChild variant="outline" size="sm" className="mt-2"><Link href="/quant/routing">查看策略路由</Link></Button>
      </section>
    </CardContent></WorkspaceSplit>
  </Card>;
}
