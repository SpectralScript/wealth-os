"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { marketIndexSections } from "@/components/layout/main-navigation";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketRegimeDecision } from "./market-regime-decision";
import { MarketRegimeDimensions } from "./market-regime-dimensions";
import { MarketReturnEvidence, MarketRotationEvidence } from "./market-regime-evidence";
import { MarketSectorRegimes, MarketSecurityRegime } from "./market-scoped-regimes";

type Regime = OpenApiSchemas["MarketRegimeV5Read"];

export function MarketRegimeV5Panel({ data, tradeDate, status, token, owner, riskTriggers, strategyRoute }: {
  data: Regime; tradeDate?: string | null; status?: OpenApiSchemas["MarketEnvironmentRead"]["status"];
  token?: string | null; owner?: string; riskTriggers?: readonly string[]; strategyRoute?: ReactNode;
}) {
  return <Card id="v5-market-regime" className="scroll-mt-24">
    <CardHeader>
      <InlineGroup align="start" justify="between">
        <CardTitle asChild><h2>市场状态模型</h2></CardTitle>
        <InlineGroup align="stretch">
          <Button asChild variant="outline" size="sm"><Link href={marketIndexSections.industries.href}>查看行业轮动</Link></Button>
          <Button asChild variant="outline" size="sm"><Link href={marketIndexSections.themes.href}>查看题材轮动</Link></Button>
          <Button asChild variant="outline" size="sm"><Link href="/quant/routing">查看策略路由</Link></Button>
        </InlineGroup>
      </InlineGroup>
    </CardHeader>
    <CardContent layout="stack">
      <MarketRegimeDecision data={data} tradeDate={tradeDate} status={status} triggers={riskTriggers} />
      {strategyRoute}
      <MarketSectorRegimes sectors={data.sectors} themes={data.themes ?? []} tradeDate={tradeDate} market={data.market} />
      {token ? <MarketSecurityRegime token={token} owner={owner} tradeDate={tradeDate} market={data.market} /> : null}
      <MarketRegimeDimensions regime={data} tradeDate={tradeDate} />
      <MarketRotationEvidence data={data} tradeDate={tradeDate} />
      <MarketReturnEvidence data={data} tradeDate={tradeDate} />
    </CardContent>
  </Card>;
}
