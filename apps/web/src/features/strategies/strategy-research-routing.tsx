"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { ExpandableCard } from "@/components/layout/expandable-card";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { ActionLink } from "@/components/layout/action-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { marketV5Label } from "@/features/market/market-mechanisms";
import { fetchStrategyResearchRoute, type StrategyResearchRoute } from "@/lib/api/strategy-versions";
import { cn } from "@/lib/utils";

import { strategyLabel, strategyProductLabels, strategyTrackLabels } from "./strategy-board-config";
import { familyLabels } from "./strategy-evidence-labels";
import { StrategyEvidencePanel } from "./strategy-evidence-panel";
import { CurrentStrategyMarketFit, routeReasons, routeVersionTone, StrategyFitMatrix, StrategyRouteStatus } from "./strategy-route-presentation";

type Version = StrategyResearchRoute["versions"][number];
type Definition = StrategyResearchRoute["definitions"][number];
type Sample = NonNullable<Version["out_of_sample"]>;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const gates = { data: "数据完整性", certification: "策略认证", market: "市场适配", health: "策略健康度", risk: "个体与组合风险" };
const gateStates = {
  passed: ["已核对", "ok"], observe: ["观察", "degraded"], pending: ["待核对", "degraded"],
  blocked: ["暂停", "failed"], skipped: ["待前序", "neutral"],
} as const satisfies Record<string, readonly [string, StatusTone]>;
const routeVersionAccent = {
  ok: "border-l-success/65", degraded: "border-l-warning/65", failed: "border-l-danger/65", neutral: "border-l-border",
} satisfies Record<StatusTone, string>;
const mechanisms = {
  fundamental_revaluation: "盈利信息与企业价值重估",
  sector_etf_rotation: "行业选择与景气、风格切换",
  leadership_momentum: "主线行业内个股的相对强势延续",
  market_rebound: "市场或行业共同抛售后的风险偏好修复",
  stock_reversal: "个股特异性冲击后的价格修复",
  sentiment_events: "短期注意力、情绪与交易需求变化",
} satisfies Record<Definition["family"], string>;

export function useStrategyResearchRoute() {
  const { accessToken, user } = useSession();
  return useQuery({
    queryKey: ["strategy-research-route", user?.id],
    queryFn: ({ signal }) => fetchStrategyResearchRoute(accessToken!, signal),
    enabled: Boolean(accessToken && user), retry: false, staleTime: 20_000, gcTime: 0,
    refetchInterval: (query) => query.state.data?.market_status === "loading" ? 3_000 : 60_000,
  });
}

export function StrategyResearchRoutingWorkspace() {
  const { accessToken, user } = useSession();
  const route = useStrategyResearchRoute();
  return <WorkspacePage title="策略路由" description="结合收盘后的市场状态和策略证据，查看哪些机会值得进一步研究。"
    actions={accessToken && user ? <>
      <Button type="button" variant="outline" disabled={route.isFetching} onClick={() => void route.refetch()}>重新核对</Button>
      <Button asChild variant="outline"><Link href="/quant/strategies">策略目录</Link></Button>
      <Button asChild variant="outline"><Link href="/quant/strategy-boards">策略看板</Link></Button>
    </> : null}
  >
    {!accessToken || !user ? <LoginRequiredState>登录后查看本人策略的研究路由。</LoginRequiredState>
      : route.isPending ? <LoadingState>正在核对市场状态与策略证据</LoadingState>
      : route.isError ? <ApiErrorAlert error={route.error} onRetry={() => void route.refetch()} />
      : <RouteOverview data={route.data} token={accessToken} owner={user.id} />}
  </WorkspacePage>;
}

function RouteOverview({ data, token, owner }: { data: StrategyResearchRoute; token: string; owner: string }) {
  const candidates = data.versions.filter((item) => item.reason === "research_review");
  const observed = data.versions.filter((item) => item.reason !== "research_review");
  const definitions = new Map(data.definitions.map((item) => [item.code, item]));
  return <>
    <WorkspaceGroup aria-label="市场与策略适配">
      <StrategyRouteStatus data={data} prominent />
      <CurrentStrategyMarketFit data={data} />
      <StrategyFitMatrix data={data} />
    </WorkspaceGroup>
    <WorkspaceGroup aria-label="路由版本与验证">
      <Card id="strategy-route-versions" className="scroll-mt-24">
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
          <CardTitle asChild><h2>本人路由版本</h2></CardTitle>
          {data.versions.length ? <span className="text-xs tabular-nums text-muted-foreground">{data.versions.length} 个已登记版本</span> : null}
        </CardHeader>
        <CardContent layout="stack">
          {!data.versions.length ? <EmptyState title="暂无已登记的策略评估版本"
            actionItems={[{ href: "/quant/strategies", label: "登记子策略与适用范围" }]}>
            在策略目录打开版本的实证复核，选择子策略和适用市场。
          </EmptyState> : <ul className="grid min-w-0 gap-3">{[...candidates, ...observed].map((item) => (
            <VersionItem key={item.id} item={item} definition={definitions.get(item.scope.sub_strategy)} token={token} owner={owner} />
          ))}</ul>}
        </CardContent>
      </Card>
      {candidates.length ? <Card>
        <CardHeading level={2} title="验证研究候选" />
        <CardContent className="flex flex-wrap gap-2">
          <Button asChild size="sm"><Link href="/quant/experiments?view=backtest">验证交易规则</Link></Button>
          <Button asChild variant="outline" size="sm"><Link href="/tasks/runs?operation=backtest.fixed">查看固定回测记录</Link></Button>
          <Button asChild variant="outline" size="sm"><Link href="/research/projects">核对研究证据</Link></Button>
        </CardContent>
      </Card> : null}
    </WorkspaceGroup>
    <ExpandableCard title="收益机制与研究周期" description="按策略类别查阅收益来源、适用品种与验证周期。" action="策略说明">
      <CardContent layout="stack">
        <div className="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {(Object.keys(familyLabels) as Definition["family"][]).map((family) => {
            const items = data.definitions.filter((item) => item.family === family);
            const details = items[0];
            if (!details) return null;
            return <section key={family} className="min-w-0 border-t border-border pt-3">
              <h3 className="text-sm font-medium">{familyLabels[family]}</h3>
              <p className="mt-1 text-sm text-muted-foreground">{mechanisms[family]} · {strategyTrackLabels[details.track]}</p>
              <ul className="mt-2 flex flex-col gap-1 text-sm">{items.map((item) => <li key={item.code}>
                {strategyLabel(item.code, item.title)}{item.product && item.product !== "stock" ? <span className="text-muted-foreground"> · {strategyProductLabels[item.product]}</span> : null}
              </li>)}</ul>
            </section>;
          })}
        </div>
        <ResearchHorizons definitions={data.definitions} />
      </CardContent>
    </ExpandableCard>
  </>;
}

function ResearchHorizons({ definitions }: { definitions: Definition[] }) {
  const families = new Map<Definition["family"], Definition>();
  for (const item of definitions) if (!families.has(item.family)) families.set(item.family, item);
  const ranges = [...families.values()].flatMap(({ family, horizon_sessions }) => (
    horizon_sessions ? [{ family, first: horizon_sessions[0], last: horizon_sessions[1] }] : []
  ));
  const upper = Math.max(30, ...ranges.map(({ last }) => last));
  const scale = (sessions: number) => Math.log(sessions) / Math.log(upper) * 100;
  const fundamental = definitions.find((item) => item.code === "A2")?.horizon;
  return <section className="border-t border-border pt-3">
    <h3 className="text-sm font-medium">初始研究周期</h3>
    <figure className="mt-3 flex flex-col gap-3">
      <figcaption className="text-sm text-muted-foreground">交易日使用对数刻度。实际持有与退出依照各版本规则。</figcaption>
      <div className="relative mb-3 h-4 tabular-nums text-muted-foreground" aria-hidden="true">
        {[1, 3, 5, 10, 20, upper].map((value) => <span key={value} className="absolute text-xs last:-translate-x-full"
          style={{ left: `${scale(value)}%` }}>{value}</span>)}
      </div>
      <ul className="flex flex-col gap-3">{ranges.map(({ family, first, last }) => (
        <li key={family} className="flex flex-col gap-1">
          <div className="flex flex-wrap justify-between gap-x-2 text-sm">
            <span>{family === "fundamental_revaluation" ? strategyLabel("A1") : familyLabels[family]}</span><span className="tabular-nums">{first}～{last} 个交易日</span>
          </div>
          <div className="relative h-2 bg-muted" aria-hidden="true">
            <span className="absolute h-full bg-primary/75" style={{ left: `${scale(first)}%`, width: `${scale(last) - scale(first)}%` }} />
          </div>
        </li>
      ))}</ul>
      {fundamental ? <p className="text-sm">
        {strategyLabel("A2")} · {fundamental}。产业证据持续时可超过一年。
      </p> : null}
      <ActionLink href="/decisions/proposals">查看调整建议</ActionLink>
    </figure>
  </section>;
}

function VersionItem({ item, definition, token, owner }: { item: Version; definition?: Definition; token: string; owner: string }) {
  const tone = routeVersionTone(item);
  return <Card asChild variant="flat" density="compact" className={cn("border-l-2", routeVersionAccent[tone])}>
    <li><CardContent layout="stack" spacing="compact">
    <InlineGroup align="start" justify="between">
      <div className="min-w-0">
        <h3 className="break-words font-medium">{item.title} · {item.version}</h3>
        <p className="text-sm text-muted-foreground">{strategyLabel(item.scope.sub_strategy, definition?.title)} · 适用 {item.scope.markets.map((code) => marketV5Label(code)).join("、")} · 复核第 {item.review_revision} 版</p>
      </div>
      <StatusPill tone={tone}>{routeReasons[item.reason]}</StatusPill>
    </InlineGroup>
    {item.gates ? <dl className="flex flex-wrap gap-2 text-sm">
      {(Object.keys(gates) as (keyof typeof gates)[]).map((gate) => {
        const [label, status] = gateStates[item.gates?.[gate] ?? "skipped"];
        return <div key={gate} className="flex flex-wrap items-center gap-1">
          <dt className="text-xs text-muted-foreground">{gates[gate]}</dt><dd><StatusPill tone={status}>{label}</StatusPill></dd>
        </div>;
      })}
    </dl> : null}
    {item.out_of_sample || item.forward ? <ContentLayout spacing="tight">
      <ContentLayout layout="pair" spacing="compact">
        {item.out_of_sample ? <ReturnSample title="样本外" sample={item.out_of_sample} /> : null}
        {item.forward ? <ReturnSample title="前向" sample={item.forward} /> : null}
      </ContentLayout>
      <p className="text-sm text-muted-foreground">{item.forward_mean_lower ? "前向样本日均净收益下降，请复核优势是否变化。" : "收益统计按归档回测的交易会话计算。"}</p>
    </ContentLayout> : null}
    <InlineGroup>
      <StrategyEvidencePanel token={token} owner={owner} version={item} />
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${item.project_id}#conclusions`}>查看研究结论</Link></Button>
      {item.gates?.risk === "pending" ? <Button asChild variant="outline" size="sm"><Link href="/risk/exposures">核对组合风险</Link></Button> : null}
    </InlineGroup>
    </CardContent></li>
  </Card>;
}

function ReturnSample({ title, sample }: { title: string; sample: Sample }) {
  const value = sample.distribution;
  return <div className="text-sm">
    <h4 className="font-medium">{title} · {instrumentLink(sample.asset_id)}</h4>
    <p className="text-muted-foreground">{sample.start} 至 {sample.end}（不含）</p>
    <p className="tabular-nums">日均净收益 {percent.format(Number(value.mean_net_return))} · {value.observations} 个会话</p>
    <p className="tabular-nums text-muted-foreground">范围 {percent.format(Number(value.minimum_return))} 至 {percent.format(Number(value.maximum_return))} · 正 {value.positive_sessions} / 平 {value.flat_sessions} / 负 {value.negative_sessions}</p>
    <ActionLink href={`/tasks/runs?operation=backtest.fixed&runId=${sample.run_id}#run-detail`}>查看回测</ActionLink>
  </div>;
}
