"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { fetchResearchProjects } from "@/lib/api/research-projects";
import { fetchStrategyResearchRoute } from "@/lib/api/strategy-versions";
import type { StrategyWatchCode } from "@/lib/api/strategy-watch";

import { boardPath, boards, strategyCodes } from "./strategy-board-config";
import { StrategyBoardMarket } from "./strategy-board-market";
import { StrategyBoardWatch, type BoardAccess } from "./strategy-board-watch";
import { familyLabels } from "./strategy-evidence-labels";

const routeLink = { href: "/quant/routing", label: "策略路由", variant: "outline" as const };

export function StrategyBoards({ strategy }: { strategy?: StrategyWatchCode }) {
  const { accessToken, status, user } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!accessToken || !user) return <LoginRequiredState>登录后查看和管理策略跟踪标的。</LoginRequiredState>;
  const access = {
    token: accessToken,
    owner: `${user.id}:${[...user.roles].sort().join(",")}`,
    canResearch: user.roles.some((role) => role === "researcher" || role === "admin"),
  };
  return strategy ? <Board key={`${access.owner}:${strategy}`} code={strategy} access={access} /> : <Directory />;
}

function Directory() {
  return <PageStack>
    <PageHeader title="策略看板" description="打开子策略，跟踪收盘条件和关注标的，发现机会后发起研究。"
      actionItems={[routeLink, { href: "/quant/strategies", label: "已登记策略版本", variant: "outline" }]} />
    <div className="grid items-start gap-4 lg:grid-cols-2 xl:grid-cols-3">
      {Object.entries(familyLabels).map(([family, label]) => (
        <Card key={family}>
          <CardHeader><CardTitle asChild><h2>{label}</h2></CardTitle></CardHeader>
          <CardContent className="flex flex-col divide-y">
            {strategyCodes.filter((code) => boards[code].family === family).map((code) => (
              <div key={code} className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0">
                <Link className="w-fit text-sm font-medium underline underline-offset-4" href={boardPath(code)}>{code} · {boards[code].title}</Link>
                <p className="text-sm text-muted-foreground">{boards[code].focus}</p>
              </div>
            ))}
          </CardContent>
        </Card>
      ))}
    </div>
  </PageStack>;
}

function Board({ code, access }: { code: StrategyWatchCode; access: BoardAccess }) {
  const route = useQuery({
    queryKey: ["strategy-board-route", access.owner],
    queryFn: ({ signal }) => fetchStrategyResearchRoute(access.token, signal),
    staleTime: 60_000,
  });
  const definition = route.data?.definitions.find((row) => row.code === code);
  const days = definition?.horizon_sessions;
  const horizon = definition?.horizon ?? (days?.length === 2 ? `${days[0]}～${days[1]} 个交易日` : null);
  return <PageStack>
    <PageHeader title={`${code} · ${boards[code].title}`} description={boards[code].focus}
      actionItems={[{ href: "/quant/strategy-boards", label: "全部策略", variant: "outline" }]}
      aside={horizon ? `初始研究周期 ${horizon}` : undefined} />
    {route.isError ? <ApiErrorAlert error={route.error} onRetry={() => void route.refetch()} /> : null}
    <StrategyBoardMarket code={code} token={access.token} owner={access.owner} route={route.data} />
    <StrategyBoardWatch code={code} access={access} />
    <BoardProjects code={code} access={access} />
    <Card>
      <CardHeader>
        <CardTitle asChild><h2>交易复核与账户跟踪</h2></CardTitle>
        <CardDescription>在券商 App 完成买卖，再把实际成交、费用和分红录入 Wealth OS，核对现金、持仓和成本。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap gap-2">
        <Button asChild variant="outline" size="sm"><Link href="/risk/exposures">复核组合风险</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href="/decisions/records">查看决定记录</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href="/decisions/external-facts">录入券商流水</Link></Button>
      </CardContent>
    </Card>
  </PageStack>;
}

function BoardProjects({ code, access }: { code: StrategyWatchCode; access: BoardAccess }) {
  const [cursor, setCursor] = useState("");
  const list = useQuery({
    queryKey: ["research-projects", access.owner, "strategy", code, cursor],
    queryFn: ({ signal }) => fetchResearchProjects(access.token, cursor, signal, code),
    retry: false,
  });
  return <Card>
    <CardHeader><CardTitle asChild><h2>从本策略发起的研究</h2></CardTitle></CardHeader>
    <CardContent className="flex flex-col gap-2">
      {list.isPending ? <LoadingState>正在读取相关项目</LoadingState>
        : list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} />
        : list.data.items.length ? <ul className="divide-y">
          {list.data.items.map((project) => <li key={project.id} className="flex flex-wrap items-start justify-between gap-2 py-2">
            <div><Link href={`/research/projects/${project.id}`} className="text-sm font-medium underline underline-offset-4">{project.title}</Link>
              <p className="text-sm text-muted-foreground">{project.question}</p></div>
            <Badge variant="outline">{project.focus}</Badge>
          </li>)}
        </ul> : <EmptyState title="本策略暂无研究项目">在跟踪标的旁点「发起研究」，可带入策略和标的。</EmptyState>}
      {list.data && (cursor || list.data.next_cursor) ? <Pager cursor={cursor} next={list.data.next_cursor}
        onChange={setCursor} disabled={list.isFetching} /> : null}
    </CardContent>
  </Card>;
}
