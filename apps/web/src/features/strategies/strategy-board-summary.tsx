import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { marketV5Label } from "@/features/market/market-mechanisms";
import type { StrategyResearchRoute } from "@/lib/api/strategy-versions";
import type { StrategyWatchCode } from "@/lib/api/strategy-watch";

import { boards, strategyProductLabels, strategyTrackLabels } from "./strategy-board-config";
import { marketFit, routeReasons } from "./strategy-route-presentation";

function readMarketFit(code: StrategyWatchCode, route: StrategyResearchRoute | undefined, pending: boolean):
  { label: string; tone: StatusTone } {
  if (!route) return { label: pending ? "正在读取市场适配" : "市场适配暂不可用", tone: "neutral" };
  if (route.market_blocker === "market_risk" || route.market === "M6") {
    return { label: "市场风控暂停新增", tone: "failed" };
  }
  if (route.market_blocker) return { label: routeReasons[route.market_blocker], tone: "degraded" };
  const fit = route.matrix?.find((row) => row.market === route.market)?.permissions[boards[code].family];
  return fit ? marketFit[fit] : { label: "市场适配待确认", tone: "neutral" };
}

export function StrategyBoardSummary({ code, route, pending }: {
  code: StrategyWatchCode; route?: StrategyResearchRoute; pending: boolean;
}) {
  const profile = boards[code];
  const definition = route?.definitions.find((row) => row.code === code);
  const days = definition?.horizon_sessions;
  const horizon = definition?.horizon ?? (days?.length === 2 ? `${days[0]}～${days[1]} 个交易日` : null);
  const versions = route?.versions.filter((item) => item.scope.sub_strategy === code).length ?? 0;
  const fit = readMarketFit(code, route, pending);
  const recovery = code === "D1" || code === "D2";

  return <Card asChild variant="flat" density="compact">
    <section aria-labelledby="strategy-summary-title">
      <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 border-b bg-muted/30">
        <CardTitle asChild><h2 id="strategy-summary-title">策略概要</h2></CardTitle>
        {definition ? <InlineGroup align="stretch" role="group" aria-label="策略定位与研究周期">
          <Badge variant="outline">{strategyTrackLabels[definition.track]}</Badge>
          {definition.product ? <Badge variant="outline">{strategyProductLabels[definition.product]}</Badge> : null}
          {horizon ? <Badge variant="outline">初始周期 {horizon}</Badge> : null}
        </InlineGroup> : null}
      </CardHeader>
      <CardContent>
        <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
          {[
            { label: "适合观察的情形", text: profile.setup },
            { label: "重点关注", text: profile.signals },
            { label: "主要风险", text: profile.risk },
          ].map(({ label, text }) => <div key={label} className="min-w-0">
            <dt className="font-medium">{label}</dt>
            <dd className="mt-1 leading-relaxed text-muted-foreground">{text}</dd>
          </div>)}
        </dl>
        <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-2 border-t pt-3 text-sm">
          {recovery ? null : <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <dt className="font-medium">市场适配</dt>
            <dd className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <StatusPill tone={fit.tone}>{fit.label}</StatusPill>
              {route?.market && route.market_date ? <span className="text-xs tabular-nums text-muted-foreground">
                {marketV5Label(route.market)} · {route.market_date}
              </span> : null}
            </dd>
          </div>}
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <dt className="font-medium">本人实证复核</dt>
            <dd className="text-muted-foreground">
              {versions > 0
                ? <Link href="/quant/routing#strategy-route-versions" className="text-foreground underline underline-offset-4">
                  已登记 {versions} 个复核版本
                </Link>
                : route ? "暂无登记版本" : pending ? "正在读取复核记录" : "复核记录暂不可用"}
            </dd>
          </div>
        </dl>
      </CardContent>
    </section>
  </Card>;
}
