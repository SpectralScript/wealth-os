"use client";

import { CardGrid } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";

import { InlineGroup } from "@/components/layout/inline-group";
import { FactGrid } from "@/components/ui/fact-grid";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { marketAmount } from "@/features/market/instrument-market-panels";
import { readStrategyBoardData } from "@/features/market/market-monitor-client";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import type { StrategyWatchCode } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatPoints, formatSignedPercent, StrategyBoardComparison } from "./strategy-board-comparison";
import { MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { formatBoardValue } from "./strategy-board-market";

const sourceStatus = { ok: "已读取", partial: "样本待补齐", empty: "暂无符合口径的记录",
  unavailable: "来源暂不可用", permission: "数据源未开通此项权限", unconfigured: "行情数据源未配置" } as const;
const titles = { earnings: "盈余惊喜与预期差", peers: "同行残差排名", events: "公司公告与题材扩散" } as const;
const number = (value: string | number | null | undefined) => value == null ? null : Number(value);
const epsFormat = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const eps = (value: string | number | null | undefined) => value == null ? "—" : epsFormat.format(Number(value));
type Security = { symbol: string; name: string };

function history(subject: HistorySubject, metric: HistoryMetric, comparison?: HistoryMetric) {
  return function renderHistoryValue(value: string | number) {
    return <MetricHistoryButton subject={subject} metric={metric} comparison={comparison}>{value}</MetricHistoryButton>;
  };
}

export function StrategyBoardSpecialData({ code, symbol, name, tradeDate, pricePending, token, owner }: {
  code: StrategyWatchCode; symbol: string; name: string; tradeDate?: string; pricePending: boolean; token: string; owner: string;
}) {
  const family = code[0];
  const scope = family === "A" ? "earnings" : family === "C" || family === "E" ? "peers" : family === "F" ? "events" : null;
  const date = scope === "peers" ? tradeDate : undefined;
  const waitingForPrice = scope === "peers" && pricePending;
  const observation = useQuery({
    queryKey: ["strategy-special-data", owner, symbol, scope, date],
    queryFn: ({ signal }) => readStrategyBoardData(token, symbol, scope!, signal, date),
    enabled: Boolean(scope) && !waitingForPrice, staleTime: 2 * 60_000, retry: false,
  });
  if (!scope) return null;

  const { earnings, peers, events } = observation.data ?? {};
  return <Card>
    <CardHeader>
      <InlineGroup justify="between">
        <CardTitle asChild><h2>{titles[scope]}</h2></CardTitle>
        <Button type="button" variant="outline" size="sm" disabled={waitingForPrice || observation.isFetching} onClick={() => void observation.refetch()}>
          刷新专项数据
        </Button>
      </InlineGroup>
      <CardDescription>{name} · {symbol}</CardDescription>
    </CardHeader>
    <CardContent layout="stack">
      {observation.isPending ? <LoadingState>正在读取策略专项数据</LoadingState> : null}
      {observation.isError ? <ApiErrorAlert error={observation.error} onRetry={() => void observation.refetch()} /> : null}
      {earnings ? <EarningsData data={earnings} target={{ name, symbol }} /> : null}
      {peers ? <PeerData data={peers} target={{ name, symbol }} reversal={family === "E"} /> : null}
      {events ? <EventData data={events} target={{ name, symbol }} /> : null}
    </CardContent>
  </Card>;
}

function EarningsData({ data, target }: { data: OpenApiSchemas["EarningsBoardRead"]; target: Security }) {
  const quarter = data.quarterly;
  const year = data.annual;
  const surprise = number(year?.surprise);
  const annual = { ...target, scope: "annual" } as const;
  const quarterly = { ...target, scope: "quarterly" } as const;
  const actual: HistoryMetric = { key: "annualEps", label: "实际基本 EPS", unit: "eps" };
  const expected: HistoryMetric = { key: "expectedEps", label: "卖方预测中位数", unit: "eps" };
  return <>
    <CardGrid embedded aria-label="策略专项数据" layout="pair">
      <Card variant="inset" density="compact">
        <CardHeader className="gap-1">
          <CardTitle asChild><h3 className="text-sm">全年 EPS 预期差</h3></CardTitle>
          <CardDescription>{year?.period ?? sourceStatus[data.annual_status]}{year?.first_information_on ? ` · 首次披露 ${year.first_information_on}` : ""}</CardDescription>
        </CardHeader>
        <CardContent layout="stack" spacing="compact">
          <p className="text-2xl font-semibold tracking-tight tabular-nums">{history(annual, {
            key: "surprise", label: "全年 EPS 预期差", unit: "percent",
          })(surprise == null ? "—" : formatSignedPercent(surprise))}</p>
          <StrategyBoardComparison title="实际与预期（元／股）"
            items={[{ label: actual.label, value: number(year?.actual_eps), history: history(annual, actual, expected) },
              { label: expected.label, value: number(year?.expected_eps), tone: "context", history: history(annual, expected, actual) }]} format={eps}
            note={year?.expected_eps != null ? history(annual, { key: "institutions", label: "预测机构数量", unit: "count" })(`${year.institutions} 家机构参与预测`) :
              `预测中位数 · ${sourceStatus[data.forecast_status]}${year?.institutions != null ? ` · ${year.institutions} 家机构` : ""}`} />
        </CardContent>
      </Card>
      <Card variant="inset" density="compact">
        <CardHeader className="gap-1">
          <CardTitle asChild><h3 className="text-sm">单季度标准化盈余惊喜（SUE）</h3></CardTitle>
          <CardDescription>{quarter?.period ?? sourceStatus[data.quarterly_status]}{quarter?.published_on ? ` · 披露 ${quarter.published_on}` : ""}</CardDescription>
        </CardHeader>
        <CardContent layout="stack" spacing="compact">
          <p className="text-2xl font-semibold tracking-tight tabular-nums">{history(quarterly, {
            key: "sue", label: "标准化盈余惊喜（SUE）", unit: "number",
          })(formatBoardValue(number(quarter?.sue)))}</p>
          <p className="text-sm text-muted-foreground">当季基本 EPS <span className="font-medium text-foreground">{history(quarterly, {
            key: "quarterEps", label: "单季度基本 EPS", unit: "eps",
          })(eps(quarter?.actual_eps))}</span> 元／股</p>
          <StrategyBoardComparison title="历史同比样本" items={[{ label: "可比季度", value: quarter?.sue_samples,
            history: history(quarterly, { key: "sueSamples", label: "历史同比样本", unit: "count" }),
          }]}
            format={(value) => `${value} 期`} maximum={8} />
        </CardContent>
      </Card>
    </CardGrid>
    <p className="text-sm text-muted-foreground">来源为 TuShare 利润表、业绩预告、快报及卖方研报。全年预期取首次披露前 180 日内每家机构最新一份预测，至少需要 3 家，预期 EPS 低于 0.01 元时不计算比例。单季 SUE 使用已披露的可比 EPS。供应商历史财报可能包含后续修订。</p>
  </>;
}

function PeerData({ data, target, reversal }: { data: OpenApiSchemas["PeerBoardRead"]; target: Security; reversal: boolean }) {
  const result = reversal ? data.reversal : data.momentum;
  const title = reversal ? "10 日残差反转排名" : "20 日残差动量排名";
  const subject = { ...target, scope: "peers" } as const;
  const score = reversal ? "标准化残差反转" : "标准化残差动量";
  return <>
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <figure aria-label={title} className="flex min-w-0 flex-col gap-3 rounded-lg bg-muted/35 p-4">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <figcaption className="text-sm font-semibold">{title}</figcaption>
          <p className="text-xs text-muted-foreground">{[data.industry_name, data.trade_date].filter(Boolean).join(" · ")}</p>
        </div>
        <p className="text-2xl font-semibold tabular-nums">{history(subject, {
          key: reversal ? "reversalRank" : "momentumRank", label: title, unit: "rank",
        })(result ? `第 ${result.rank} 名` : "—")}
          {result ? <span className="ml-2 text-sm font-normal text-muted-foreground">{history(subject, {
            key: reversal ? "reversalSamples" : "momentumSamples", label: "有效同行样本数", unit: "count",
          })(`共 ${result.sample_size} 只`)}</span> : null}</p>
        {result ? <div aria-hidden="true" className="flex flex-col gap-2">
          <div className="relative mx-2 h-1.5 rounded-full bg-border">
            <span className="absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-background bg-primary ring-1 ring-primary"
              style={{ left: `${result.sample_size > 1 ? (result.rank - 1) / (result.sample_size - 1) * 100 : 0}%` }} />
          </div>
          <div className="flex justify-between text-xs text-muted-foreground"><span>第 1 名</span><span>第 {result.sample_size} 名</span></div>
        </div> : null}
        <p className="text-xs text-muted-foreground">{reversal ? "越靠前，过去的负残差偏离越大。" : "越靠前，过去的个股残差动量越强。"}</p>
      </figure>
      <ContentLayout>
        <FactGrid facts={[
          { label: score, value: history(subject, { key: reversal ? "reversalScore" : "momentumScore", label: score, unit: "number" })(formatBoardValue(result?.score)) },
          { label: "行业成分与连续归属样本", value: history(subject, { key: "members", label: "行业成分数", unit: "count" },
            { key: "eligibleMembers", label: "持续归属样本数", unit: "count" })(data.member_count == null ? "—" : `${data.member_count} 只成分 · ${data.eligible_members ?? 0} 只连续归属`) },
        ]} />
        <StrategyBoardComparison title="交易日覆盖" items={[{ label: `已核验交易日（需 ${data.required_sessions} 日）`, value: data.verified_sessions,
          history: history(subject, { key: "verifiedSessions", label: "已核验交易日数", unit: "count" }),
        }]}
          maximum={data.required_sessions} format={(value) => `${value} 日`} />
      </ContentLayout>
    </div>
    {!result ? <p className="text-sm text-muted-foreground">{sourceStatus[data.status === "ok" ? "partial" : data.status]}。至少需要 5 只有完整同行数据的证券。</p> : null}
    <p className="text-sm text-muted-foreground">按观察日生效的申万成分和同日行情计算，市场基准为沪深300。名次分母为实际纳入回归的证券数。并列分数使用相同名次。</p>
  </>;
}

function EventData({ data, target }: { data: OpenApiSchemas["EventBoardRead"]; target: Security }) {
  const announcements = data.announcements ?? [];
  const themes = data.themes ?? [];
  return <>
    <section className="flex min-w-0 flex-col gap-2" aria-label="公司公告时间线">
      <InlineGroup justify="between">
        <h3 className="text-sm font-semibold">近 30 日公司公告（最多 12 条）</h3>
        {history({ ...target, scope: "events" }, { key: "announcements", label: "公告披露数量", unit: "count" })("查看历次公告")}
      </InlineGroup>
      {announcements.length ? <ol className="ml-1.5 flex flex-col gap-4 border-l pl-4">
        {announcements.map((row) => <li key={row.id} className="relative flex min-w-0 flex-col gap-1 text-sm">
          <span aria-hidden="true" className="absolute -left-[21px] top-1 size-2 rounded-full bg-primary ring-2 ring-card" />
          <span className="text-xs tabular-nums text-muted-foreground">
            {row.date_only ? `${todayChinaIsoDate(new Date(row.published_at))}（仅日期）` : formatChinaDateTime(row.published_at)}
          </span>
          <span className="min-w-0 break-words font-medium">{row.title}</span>
          {row.source_url ? <a className="w-fit text-xs text-primary underline underline-offset-4" href={row.source_url} target="_blank" rel="noopener noreferrer" aria-label={`查看公告原文 ${row.title}`}>查看原文</a> : null}
        </li>)}
      </ol> : <p className="text-sm text-muted-foreground">{sourceStatus[data.announcement_status]}</p>}
    </section>
    <section className="flex min-w-0 flex-col gap-2" aria-label="关联题材扩散">
      <h3 className="text-sm font-semibold">关联题材扩散</h3>
      <p className="text-xs text-muted-foreground">{data.theme_date ? `${data.theme_date} · ` : ""}从行情工作区配置的题材指数成分查找关联，已核对 {data.scanned_themes ?? 0} / {data.configured_themes || "—"} 个题材。公告为公司披露，扩散为成分股价格表现。</p>
      {themes.length ? <ContentLayout layout="pair" spacing="compact">
        {themes.map(({ theme, member_count }) => {
          const subject = { scope: "theme", symbol: theme.symbol, name: theme.name } as const;
          return <Card key={theme.symbol} variant="inset" density="compact">
          <CardHeader className="gap-1">
            <CardTitle asChild><h4 className="text-sm">{theme.name}</h4></CardTitle>
            <CardDescription>成分 {theme.membership_date ?? "—"} · 成交额 {history(subject,
              { key: "amount", label: "题材成分成交额", unit: "amount" })(marketAmount(theme.internals?.amount_cny))}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col items-start gap-2">
            <div className="w-full"><StrategyBoardComparison title="参与广度" items={[
              { label: `当天上涨（${theme.internals?.advance_eligible ?? "—"} / ${member_count} 只可算）`, value: theme.internals?.advance_ratio,
                history: history(subject, { key: "advance", label: "成分股上涨占比", unit: "percent" }) },
              { label: `高于 20 日均线（${theme.internals?.ma20_eligible ?? "—"} / ${member_count} 只可算）`, value: theme.internals?.above_ma20, tone: "context",
                history: history(subject, { key: "aboveMa20", label: "高于 20 日均线的成分占比", unit: "percent" }) },
            ]} format={(value) => formatBoardValue(value, "percent")} maximum={1} /></div>
            <Badge variant="outline" className="whitespace-normal">{history(subject, {
              key: "breadthChange5", label: "广度近 5 日变化", unit: "points",
            })(`广度近 5 日 ${theme.internals?.above_ma20_change_5 == null ? "—" : formatPoints(theme.internals.above_ma20_change_5)}`)}</Badge>
          </CardContent>
        </Card>; })}
      </ContentLayout> : <p className="text-sm text-muted-foreground">{data.theme_status === "empty" ? "当前已核对的题材成分中暂无该标的" : sourceStatus[data.theme_status]}</p>}
    </section>
  </>;
}
