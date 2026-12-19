"use client";

import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { useStrategyResearchRoute } from "@/features/strategies/strategy-research-routing";
import { CurrentStrategyMarketFit, StrategyRouteStatus } from "@/features/strategies/strategy-route-presentation";

export function MarketOpportunityPanel() {
  const { accessToken } = useSession();
  const route = useStrategyResearchRoute();
  return <Card aria-labelledby="market-opportunity-title">
    <CardHeader className="flex-row flex-wrap items-center justify-between gap-3">
      <CardTitle asChild className="text-base">
        <h2 id="market-opportunity-title" className="scroll-mt-24">策略路由</h2>
      </CardTitle>
      <Button asChild variant="outline" size="sm"><Link href="/quant/routing">查看路由详情</Link></Button>
    </CardHeader>
    <CardContent layout="grid" spacing="compact">
      {!accessToken ? <LoginRequiredState>登录后查看本人策略的研究路由。</LoginRequiredState>
        : route.isPending ? <LoadingState>正在核对市场状态与策略证据</LoadingState>
        : route.isError ? <ApiErrorAlert error={route.error} onRetry={() => void route.refetch()} />
        : <>
          <StrategyRouteStatus data={route.data} />
          <CurrentStrategyMarketFit data={route.data} compact />
        </>}
    </CardContent>
  </Card>;
}
