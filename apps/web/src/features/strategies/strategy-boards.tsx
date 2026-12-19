"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CardGrid, WorkspaceGroup } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { PolicyCapitalContext, policyCapitalHref } from "@/features/market/policy-capital-context";
import { fetchResearchProjects } from "@/lib/api/research-projects";
import { fetchStrategyResearchRoute } from "@/lib/api/strategy-versions";
import type { StrategyWatchCode } from "@/lib/api/strategy-watch";

import { boards, strategyLabel } from "./strategy-board-config";
import { EarningsBoardRanking } from "./earnings-board-ranking";
import { FundamentalBoardProject } from "./fundamental-board-project";
import { LeadingBoardProject } from "./leading-board-project";
import { RecoveryBoardProject } from "./recovery-board-project";
import { RecoveryRadar } from "./recovery-radar";
import { RecoveryMarketFit } from "./recovery-market-fit";
import { ReversalBoardProject } from "./reversal-board-project";
import { ReversalRadar } from "./reversal-radar";
import { RotationBoardProject } from "./rotation-board-project";
import { SentimentBoardResearch } from "./sentiment-board-research";
import { StrategyBoardMarket } from "./strategy-board-market";
import { StrategyBoardSummary } from "./strategy-board-summary";
import { StrategyBoardWatch, type BoardAccess } from "./strategy-board-watch";
import { factorValidationLink, strategyBoardPath } from "./strategy-workflow-links";

const RecoveryMonitor = dynamic(() => import("./recovery-monitor").then((mod) => mod.RecoveryMonitor), {
  loading: () => <LoadingState>正在打开修复阶段监测</LoadingState>,
});
const RecoveryMarketEvents = dynamic(() => import("./recovery-market-events").then((mod) => mod.RecoveryMarketEvents), {
  loading: () => <LoadingState>正在打开宽基修复事件</LoadingState>,
});

export function StrategyBoard({ strategy, recoveryTarget }: { strategy: StrategyWatchCode; recoveryTarget?: string }) {
  const { accessToken, status, user } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!accessToken || !user) return <LoginRequiredState>登录后查看和管理策略跟踪标的。</LoginRequiredState>;
  const access = {
    token: accessToken,
    owner: `${user.id}:${[...user.roles].sort().join(",")}`,
    canResearch: user.roles.some((role) => role === "researcher" || role === "admin"),
  };
  return <Board key={`${access.owner}:${strategy}`} code={strategy} access={access} userId={user.id} recoveryTarget={recoveryTarget} />;
}

function boardView(id: string, fallback: string) {
  switch (id) {
    case "strategy-comparison":
    case "strategy-watch": return "strategy-watch";
    case "recovery-events":
    case "strategy-market": return "strategy-market";
    case "strategy-execution":
    case "strategy-projects": return "strategy-projects";
    default: return fallback;
  }
}

function Board({ code, access, userId, recoveryTarget }: {
  code: StrategyWatchCode; access: BoardAccess; userId: string; recoveryTarget?: string;
}) {
  const recovery = code === "D1" || code === "D2" ? code : null;
  const firstView = recovery ? "recovery-state" : "strategy-watch";
  const [view, setView] = useState(firstView);

  useEffect(() => {
    function followAnchor() {
      const id = window.location.hash.slice(1);
      const next = boardView(id, firstView);
      setView(next);
      if (id) requestAnimationFrame(() => {
        document.getElementById(id)?.scrollIntoView({ block: "start" });
      });
    }
    followAnchor();
    window.addEventListener("hashchange", followAnchor);
    window.addEventListener("popstate", followAnchor);
    return () => {
      window.removeEventListener("hashchange", followAnchor);
      window.removeEventListener("popstate", followAnchor);
    };
  }, [firstView]);

  function switchView(next: string) {
    setView(next);
    const url = new URL(window.location.href);
    url.hash = next;
    window.history.replaceState(null, "", url);
  }

  const [selectedRecovery, setSelectedRecovery] = useState(recoveryTarget ?? "");
  const recoveryIndustry = code === "D2" && /^\d{6}\.SI$/.test(selectedRecovery) ? selectedRecovery : "";
  function selectRecovery(target: string) {
    setSelectedRecovery(target);
    const url = new URL(window.location.href);
    if (target) url.searchParams.set("recovery", target);
    else url.searchParams.delete("recovery");
    window.history.replaceState(null, "", url);
  }
  const route = useQuery({
    queryKey: ["strategy-board-route", access.owner],
    queryFn: ({ signal }) => fetchStrategyResearchRoute(access.token, signal),
    staleTime: 60_000,
  });
  return <WorkspacePage title={strategyLabel(code)} description={boards[code].purpose}
    actionItems={[
      { href: strategyBoardPath, label: "全部策略", variant: "outline" },
      factorValidationLink,
      ...(code === "D1" || code === "D2"
        ? [{ href: policyCapitalHref, label: "政策资金监测", variant: "outline" as const }] : []),
    ]}
  >
    {!recovery ? <StrategyBoardSummary code={code} route={route.data} pending={route.isPending} /> : null}
    {route.isError ? <ApiErrorAlert error={route.error} onRetry={() => void route.refetch()} /> : null}
    <Tabs value={view} onValueChange={switchView} activationMode="manual" className="min-w-0">
      <TabsList aria-label="策略看板视图" level={2}>
        {recovery && <TabsTrigger value="recovery-state">修复监测</TabsTrigger>}
        <TabsTrigger value="strategy-watch">标的跟踪</TabsTrigger>
        <TabsTrigger value="strategy-market">市场与线索</TabsTrigger>
        <TabsTrigger value="strategy-projects">研究与账户</TabsTrigger>
      </TabsList>
      {recovery && (
        <TabsContent value="recovery-state" forceMount hidden={view !== "recovery-state"} className="grid gap-[var(--workspace-gap)] data-[state=inactive]:hidden">
            {recovery === "D2" ? <RecoveryMarketFit access={access} scope={recovery} selected={recoveryIndustry} setSelected={selectRecovery} /> : null}
            <div id="recovery-state" className="min-w-0 scroll-mt-24">
              <RecoveryMonitor access={access} scope={recovery} target={recovery === "D2" ? recoveryIndustry : selectedRecovery}
                onTargetChange={selectRecovery} />
            </div>
            {recovery === "D1" ? <RecoveryMarketFit access={access} scope={recovery} selected={recoveryIndustry} setSelected={selectRecovery} /> : null}
        </TabsContent>
      )}
      <TabsContent value="strategy-watch" forceMount hidden={view !== "strategy-watch"} className="grid gap-[var(--workspace-gap)] data-[state=inactive]:hidden">
        <StrategyBoardWatch code={code} access={access} />
      </TabsContent>
      <TabsContent value="strategy-market" forceMount hidden={view !== "strategy-market"} className="grid gap-[var(--workspace-gap)] data-[state=inactive]:hidden">
        <WorkspaceGroup id="strategy-market" aria-label="市场与研究线索" className="scroll-mt-24">
          {recovery === "D1" ? <RecoveryMarketEvents access={access} onIndex={(target) => { selectRecovery(target); setView("recovery-state"); }} /> : null}
          <StrategyBoardMarket code={code} token={access.token} owner={access.owner} route={route.data} />
          {recovery ? <PolicyCapitalContext token={access.token} owner={userId} /> : null}
          {recovery ? <details className="min-w-0">
            <summary className="cursor-pointer py-2 text-sm font-medium">查看策略概要与实证复核</summary>
            <StrategyBoardSummary code={code} route={route.data} pending={route.isPending} />
          </details> : null}
          {recovery === "D2" ? <RecoveryRadar access={access} scope={recovery} /> : null}
          {recovery === "D1" ? <details className="min-w-0">
            <summary className="cursor-pointer py-2 text-sm font-medium">查看按指数保存的研究快照</summary>
            <RecoveryRadar access={access} scope={recovery} />
          </details> : null}
          {code === "E1" ? <ReversalRadar access={access} /> : null}
          {code === "F1" || code === "F2" ? <SentimentBoardResearch scope={code} access={access} /> : null}
          {code === "A1" ? <EarningsBoardRanking access={access} /> : null}
        </WorkspaceGroup>
      </TabsContent>
      <TabsContent value="strategy-projects" forceMount hidden={view !== "strategy-projects"} className="grid gap-[var(--workspace-gap)] data-[state=inactive]:hidden">
        <CardGrid aria-label="研究与账户跟踪" layout="aside">
          <BoardProjects code={code} access={access} />
          <Card id="strategy-execution" className="scroll-mt-24">
            <CardHeading level={2} title="交易复核与账户跟踪"
              description="在券商 App 完成买卖，再把实际成交、费用和分红录入 Wealth OS，核对现金、持仓和成本。" />
            <CardContent className="flex flex-wrap gap-2 xl:flex-col xl:items-start">
              <Button asChild variant="outline" size="sm"><Link href="/risk/exposures">复核组合风险</Link></Button>
              <Button asChild variant="outline" size="sm"><Link href="/decisions/records">查看决策记录</Link></Button>
              <Button asChild variant="outline" size="sm"><Link href="/decisions/external-facts">录入券商流水</Link></Button>
            </CardContent>
          </Card>
        </CardGrid>
      </TabsContent>
    </Tabs>
  </WorkspacePage>;
}

function BoardProjects({ code, access }: { code: StrategyWatchCode; access: BoardAccess }) {
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [focused, setFocused] = useState("");
  const fundamental = code === "A1" || code === "A2" ? code : null;
  const rotation = code === "B1" || code === "B2";
  const reversal = code === "E1" || code === "E2" ? code : null;
  const recovery = code === "D1" || code === "D2" ? code : null;
  const leading = code === "C1" || code === "C2" || code === "C3" ? code : null;
  const list = useQuery({
    queryKey: ["research-projects", access.owner, "strategy", code, cursor],
    queryFn: ({ signal }) => fetchResearchProjects(access.token, cursor, signal, code),
    retry: false,
  });
  return <Card id="strategy-projects" className="scroll-mt-24">
    <CardHeading level={2} title="从本策略发起的研究" />
    <CardContent layout="stack" spacing="tight">
      {list.isPending ? <LoadingState>正在读取相关项目</LoadingState>
        : list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} />
        : list.data.items.length ? <ul className="divide-y">
          {list.data.items.map((project) => <li key={project.id} className="flex flex-col gap-2 py-2">
            <InlineGroup align="start" justify="between">
              <div><Link href={`/research/projects/${project.id}`} className="text-sm font-medium underline underline-offset-4">{project.title}</Link>
                <p className="text-sm text-muted-foreground">{project.question}</p></div>
              <InlineGroup><Badge variant="outline">{project.focus}</Badge>
                {fundamental || rotation || leading || recovery || reversal ? <Button type="button" size="sm" variant="outline" aria-expanded={focused === project.id}
                  onClick={() => setFocused(focused === project.id ? "" : project.id)}>{focused === project.id ? "收起研究进度" : rotation ? "查看轮动研究" : leading ? "查看龙头研究" : recovery ? "查看修复进度" : reversal ? "查看反转进度" : "查看研究进度"}</Button> : null}
              </InlineGroup>
            </InlineGroup>
            {reversal && focused === project.id ? <ReversalBoardProject key={project.id} id={project.id} scope={reversal} access={access} /> : null}
            {recovery && focused === project.id ? <RecoveryBoardProject key={project.id} id={project.id} scope={recovery} access={access} /> : null}
            {leading && focused === project.id ? <LeadingBoardProject key={project.id} id={project.id} shape={leading} access={access} /> : null}
            {rotation && focused === project.id ? <RotationBoardProject key={project.id} id={project.id} access={access} /> : null}
            {fundamental && focused === project.id ? <FundamentalBoardProject key={project.id} code={fundamental} id={project.id} access={access} /> : null}
          </li>)}
        </ul> : <EmptyState title="本策略暂无研究项目">在跟踪标的旁点「发起研究」，可带入策略和标的。</EmptyState>}
      {list.data && (cursor || list.data.next_cursor) ? <Pager label="研究项目" path={cursorPath} next={list.data.next_cursor}
        onChange={setCursor} disabled={list.isFetching} /> : null}
    </CardContent>
  </Card>;
}
