"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useId, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { LoadingState, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { useStrategyResearchRoute } from "@/features/strategies/strategy-research-routing";
import { StrategyMarketFit } from "@/features/strategies/strategy-route-presentation";

import { marketV5Label } from "./market-mechanisms";

export function MarketOpportunitySimulator() {
  const id = useId();
  const { accessToken } = useSession();
  const [market, setMarket] = useState("M2");
  const route = useStrategyResearchRoute();

  if (!accessToken) return <LoginRequiredState>登录后查看市场适配情景。</LoginRequiredState>;
  if (route.isPending) return <LoadingState>正在读取市场适配矩阵</LoadingState>;
  if (route.isError) return <ApiErrorAlert error={route.error} onRetry={() => void route.refetch()} />;
  const matrix = route.data.matrix ?? [];
  const row = matrix.find((item) => item.market === market);
  if (!row) return <EmptyState title="暂无可用的市场适配矩阵" />;

  return <ContentLayout layout="grid" spacing="compact">
    <Field className="max-w-xs">
      <FieldLabel htmlFor={id}>假设市场环境</FieldLabel>
      <Select value={market} onValueChange={setMarket}>
        <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>
          {matrix.map((item) => <SelectItem key={item.market} value={item.market}>
            {marketV5Label(item.market)}
          </SelectItem>)}
        </SelectGroup></SelectContent>
      </Select>
    </Field>
    <p className="text-sm text-muted-foreground">情景对照仅显示市场适配。当前策略资格和风险审核请查看策略路由。</p>
    <StrategyMarketFit row={row} definitions={route.data.definitions} />
  </ContentLayout>;
}
