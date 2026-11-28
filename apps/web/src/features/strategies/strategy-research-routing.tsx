"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { marketV5Names } from "@/features/market/market-mechanisms";
import { fetchStrategyResearchRoute, type StrategyResearchRoute } from "@/lib/api/strategy-versions";

import { familyLabels } from "./strategy-evidence-labels";
import { StrategyEvidencePanel } from "./strategy-evidence-panel";

type Version = StrategyResearchRoute["versions"][number];
type Definition = StrategyResearchRoute["definitions"][number];
type Sample = NonNullable<Version["out_of_sample"]>;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const reasons = {
  market_data: "市场数据待齐", market_confirmation: "市场状态待确认", market_risk: "市场风控暂停研究路由",
  market_mismatch: "当前市场超出适用范围", version_unavailable: "策略版本或制品不可用",
  matrix_pause: "当前环境暂停新增准入", matrix_observe: "当前环境仅做条件观察",
  evidence_pending: "策略资格待复核", missing_sample: "需明确两个验证阶段的归档回测",
  product_scope: "待补对应 ETF 的可验真归档回测",
  different_inputs: "两阶段的证券、参数、起始资金或基准口径有差异",
  health_evidence_pending: "待补同环境历史分布，可纸面跟踪",
  nonpositive_sample: "至少一个阶段的日均净收益未超过零", research_review: "可进入人工研究复核",
} satisfies Record<Version["reason"], string>;
const risks = { low: "低", normal: "正常", high: "高", veto: "否决", unknown: "待核验" };
const tracks = { core: "核心研究", candidate: "研究候选", experimental: "进阶实验" };
const products = { stock: "股票", sector_etf: "行业 ETF", broad_market_etf: "宽基 ETF" };
const fitLabels = { priority: "优先研究", observe: "条件观察", pause: "暂停新增" };
const gates = { data: "数据完整性", certification: "策略认证", market: "市场适配", health: "策略健康度", risk: "个体与组合风险" };
const gateStates = { passed: "已核对", observe: "观察", pending: "待核对", blocked: "暂停", skipped: "待前序" };
const matrixColumns = ["fundamental_revaluation", "sector_etf_rotation", "leadership_momentum", "market_rebound", "stock_reversal", "sentiment_events"] as const;
const mechanisms = {
  fundamental_revaluation: "盈利信息与企业价值重估",
  sector_etf_rotation: "行业选择与景气、风格切换",
  leadership_momentum: "主线行业内个股的相对强势延续",
  market_rebound: "市场或行业共同抛售后的风险偏好修复",
  stock_reversal: "个股特异性冲击后的价格修复",
  sentiment_events: "短期注意力、情绪与交易需求变化",
} satisfies Record<Definition["family"], string>;

export function StrategyResearchRoutingWorkspace() {
  const { accessToken, user } = useSession();
  const route = useQuery({
    queryKey: ["strategy-research-route", user?.id],
    queryFn: ({ signal }) => fetchStrategyResearchRoute(accessToken!, signal),
    enabled: Boolean(accessToken && user), retry: false, staleTime: 20_000, gcTime: 0,
    refetchInterval: (query) => query.state.data?.market_status === "loading" ? 3_000 : 60_000,
  });
  return <PageStack>
    <PageHeader title="策略研究路由" description="依据收盘状态和已核对的策略证据，选择待人工复核的研究机会。"
      actions={accessToken && user ? <>
        <Button type="button" variant="outline" disabled={route.isFetching} onClick={() => void route.refetch()}>重新核对</Button>
        <Button asChild variant="outline"><Link href="/quant/strategies">策略目录</Link></Button>
        <Button asChild variant="outline"><Link href="/quant/strategy-boards">策略看板</Link></Button>
      </> : null} />
    {!accessToken || !user ? <LoginRequiredState>登录后查看本人策略的研究路由。</LoginRequiredState>
      : route.isPending ? <LoadingState>正在核对市场状态与策略证据</LoadingState>
      : route.isError ? <ApiErrorAlert error={route.error} onRetry={() => void route.refetch()} />
      : <RouteOverview data={route.data} token={accessToken} owner={user.id} />}
  </PageStack>;
}

function RouteOverview({ data, token, owner }: { data: StrategyResearchRoute; token: string; owner: string }) {
  const candidates = data.versions.filter((item) => item.reason === "research_review");
  const observed = data.versions.filter((item) => item.reason !== "research_review");
  const definitions = new Map(data.definitions.map((item) => [item.code, item]));
  return <>
    <Alert>
      <AlertTitle>{data.mode === "cash" ? "现金观察" : `${candidates.length} 个策略版本可进入研究复核`}</AlertTitle>
      <AlertDescription>
        {data.market_blocker ? <p>{reasons[data.market_blocker]}。</p> : data.mode === "cash" ? <p>当前条件下暂无符合复核条件的版本。</p> : <p>继续核对当期产业与事件证据、右侧确认、组合风险和可成交性，再由人工决定。</p>}
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {data.market_date ? <span>收盘日 {data.market_date}</span> : null}
          {data.market ? <span>{data.market} · {marketV5Names[data.market]}</span> : null}
          {data.market_labels?.filter((label) => label !== data.market).length ? <span>
            同日标签 {data.market_labels.filter((label) => label !== data.market).join("、")}
          </span> : null}
          {data.market_risk ? <span>市场风险 {risks[data.market_risk]}</span> : null}
          <Link className="underline underline-offset-4" href="/market/overview#v5-market-regime">查看市场依据</Link>
          <Link className="underline underline-offset-4" href="/portfolio/positions">核对已有持仓</Link>
        </div>
      </AlertDescription>
    </Alert>
    {data.matrix?.length ? <Card>
      <CardHeader><CardTitle asChild><h2>市场适配矩阵</h2></CardTitle></CardHeader>
      <CardContent>
        <Table aria-label="市场环境与策略适配矩阵" className="min-w-[40rem]">
          <TableHeader><TableRow>
            <TableHead scope="col">市场状态</TableHead>
            {matrixColumns.map((family, index) => <TableHead key={family} scope="col" title={familyLabels[family]}>{"ABCDEF"[index]}</TableHead>)}
          </TableRow></TableHeader>
          <TableBody>{data.matrix.map((row) => <TableRow key={row.market} data-state={data.market === row.market ? "selected" : undefined}>
            <TableHead scope="row">{row.market} · {marketV5Names[row.market]}</TableHead>
            {matrixColumns.map((family) => {
              const fit = row.permissions[family];
              return <TableCell key={family}><Badge variant={fit === "pause" ? "outline" : "secondary"}>{fitLabels[fit]}</Badge></TableCell>;
            })}
          </TableRow>)}</TableBody>
        </Table>
        <p className="mt-2 text-sm text-muted-foreground">适配矩阵用于新增机会研究。已有模拟头寸继续按原规则和风险流程核对。</p>
      </CardContent>
    </Card> : null}
    <Card>
      <CardHeader><CardTitle asChild><h2>本人路由版本</h2></CardTitle></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {!data.versions.length ? <EmptyState title="暂无已登记的路由版本"
          actionItems={[{ href: "/quant/strategies", label: "登记子策略与适用范围" }]}>
          在策略目录打开版本的实证复核，选择子策略和适用市场。
        </EmptyState> : <ul className="divide-y">{[...candidates, ...observed].map((item) => (
          <VersionItem key={item.id} item={item} definition={definitions.get(item.scope.sub_strategy)} token={token} owner={owner} />
        ))}</ul>}
      </CardContent>
    </Card>
    {candidates.length ? <Card>
      <CardHeader><CardTitle asChild><h2>复核与执行入口</h2></CardTitle></CardHeader>
      <CardContent className="flex flex-wrap gap-2">
        <Button asChild variant="outline" size="sm"><Link href="/risk/exposures">组合风险</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href="/decisions/records">人工决定</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href="/tasks/runs?operation=backtest.fixed">模拟与固定回测</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href="/portfolio/positions">持仓核对</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href="/reviews/attribution">结果归因</Link></Button>
      </CardContent>
    </Card> : null}
    <Card>
      <CardHeader><CardTitle asChild><h2>收益机制与研究周期</h2></CardTitle></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        <div className="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {(Object.keys(familyLabels) as Definition["family"][]).map((family) => {
            const items = data.definitions.filter((item) => item.family === family);
            const details = items[0];
            if (!details) return null;
            return <section key={family} className="min-w-0 border-t border-border pt-3">
              <h3 className="text-sm font-medium">{familyLabels[family]}</h3>
              <p className="mt-1 text-sm text-muted-foreground">{mechanisms[family]} · {tracks[details.track]}</p>
              <ul className="mt-2 flex flex-col gap-1 text-sm">{items.map((item) => <li key={item.code}>
                {item.code} · {item.title}{item.product && item.product !== "stock" ? <span className="text-muted-foreground"> · {products[item.product]}</span> : null}
              </li>)}</ul>
            </section>;
          })}
        </div>
        <ResearchHorizons definitions={data.definitions} />
      </CardContent>
    </Card>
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
  return <details className="border-t border-border pt-3">
    <summary className="cursor-pointer text-sm font-medium">初始研究周期</summary>
    <figure className="mt-3 flex flex-col gap-3">
      <figcaption className="text-sm text-muted-foreground">交易日使用对数刻度。实际持有与退出依照各版本规则。</figcaption>
      <div className="relative mb-3 h-4 tabular-nums text-muted-foreground" aria-hidden="true">
        {[1, 3, 5, 10, 20, upper].map((value) => <span key={value} className="absolute text-xs last:-translate-x-full"
          style={{ left: `${scale(value)}%` }}>{value}</span>)}
      </div>
      <ul className="flex flex-col gap-3">{ranges.map(({ family, first, last }) => (
        <li key={family} className="flex flex-col gap-1">
          <div className="flex flex-wrap justify-between gap-x-2 text-sm">
            <span>{family === "fundamental_revaluation" ? "A1 · 盈余超预期漂移" : familyLabels[family]}</span><span className="tabular-nums">{first}～{last} 个交易日</span>
          </div>
          <div className="relative h-2 bg-muted" aria-hidden="true">
            <span className="absolute h-full bg-primary/75" style={{ left: `${scale(first)}%`, width: `${scale(last) - scale(first)}%` }} />
          </div>
        </li>
      ))}</ul>
      {fundamental ? <p className="text-sm">
        A2 · 产业景气重估 · {fundamental}。产业证据持续时可超过一年。
      </p> : null}
      <Link className="w-fit text-sm underline underline-offset-4" href="/portfolio/targets">查看独立资产配置</Link>
    </figure>
  </details>;
}

function VersionItem({ item, definition, token, owner }: { item: Version; definition?: Definition; token: string; owner: string }) {
  return <li className="flex min-w-0 flex-col gap-3 py-4 first:pt-0 last:pb-0">
    <div className="flex min-w-0 flex-wrap items-start justify-between gap-2">
      <div className="min-w-0">
        <h3 className="break-words font-medium">{item.title} · {item.version}</h3>
        <p className="text-sm text-muted-foreground">{item.scope.sub_strategy} · {definition?.title} · 适用 {item.scope.markets.join("、")} · 复核第 {item.review_revision} 版</p>
      </div>
      <Badge className="whitespace-normal" variant={item.reason === "research_review" ? "default" : "outline"}>{reasons[item.reason]}</Badge>
    </div>
    {item.gates ? <dl className="flex flex-wrap gap-2 text-sm">
      {(Object.keys(gates) as (keyof typeof gates)[]).map((gate) => <div key={gate} className="flex flex-wrap items-center gap-1">
        <dt className="text-muted-foreground">{gates[gate]}</dt><dd><Badge variant="outline">{gateStates[item.gates?.[gate] ?? "skipped"]}</Badge></dd>
      </div>)}
    </dl> : null}
    {item.out_of_sample || item.forward ? <div className="flex flex-col gap-2">
      <div className="grid gap-3 sm:grid-cols-2">
        {item.out_of_sample ? <ReturnSample title="样本外" sample={item.out_of_sample} /> : null}
        {item.forward ? <ReturnSample title="前向" sample={item.forward} /> : null}
      </div>
      <p className="text-sm text-muted-foreground">{item.forward_mean_lower ? "前向样本日均净收益下降，请复核优势是否变化。" : "收益统计按归档回测的交易会话计算。"}</p>
    </div> : null}
    <div className="flex flex-wrap items-center gap-2">
      <StrategyEvidencePanel token={token} owner={owner} version={item} />
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${item.project_id}#conclusions`}>查看研究结论</Link></Button>
      {item.gates?.risk === "pending" ? <Button asChild variant="outline" size="sm"><Link href="/risk/exposures">核对组合风险</Link></Button> : null}
    </div>
  </li>;
}

function ReturnSample({ title, sample }: { title: string; sample: Sample }) {
  const value = sample.distribution;
  return <div className="text-sm">
    <h4 className="font-medium">{title} · {sample.asset_id}</h4>
    <p className="text-muted-foreground">{sample.start} 至 {sample.end}（不含）</p>
    <p className="tabular-nums">日均净收益 {percent.format(Number(value.mean_net_return))} · {value.observations} 个会话</p>
    <p className="tabular-nums text-muted-foreground">范围 {percent.format(Number(value.minimum_return))} 至 {percent.format(Number(value.maximum_return))} · 正 {value.positive_sessions} / 平 {value.flat_sessions} / 负 {value.negative_sessions}</p>
    <Link className="underline underline-offset-4" href={`/tasks/runs?operation=backtest.fixed&runId=${sample.run_id}#run-detail`}>查看回测</Link>
  </div>;
}
