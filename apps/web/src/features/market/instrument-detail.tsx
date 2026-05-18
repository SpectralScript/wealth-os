"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fetchInstrumentProfile, fetchNewsArticles, fetchSignals } from "@/lib/api-client";
import type { DailyBarRead } from "@/types/market-data";
import type { InstrumentDataFreshnessRead, InstrumentRead } from "@/types/market";
import type { NewsArticleRead } from "@/types/news";
import type { SignalRead } from "@/types/strategy";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type InstrumentDetailProps = {
  accessToken: string | null;
  marketCode: string;
  symbol: string;
};

const fieldLabels = {
  instrument_type: "证券类型",
  lot_size: "每手股数",
  tick_size: "最小报价单位",
  listing_status: "上市状态",
};

function directionText(direction: string) {
  return direction === "buy" ? "买入" : direction === "sell" ? "卖出" : direction;
}

function statusText(status: string) {
  const labels: Record<string, string> = {
    active: "生效中",
    dismissed: "已忽略",
    expired: "已过期",
  };
  return labels[status] ?? status;
}

function freshnessStatusText(status: string) {
  const labels: Record<string, string> = {
    fresh: "正常",
    stale: "滞后",
    missing: "缺失",
    unknown: "未知",
  };
  return labels[status] ?? status;
}

function freshnessTone(status: string) {
  if (status === "fresh") {
    return "ok";
  }
  if (status === "stale") {
    return "degraded";
  }
  if (status === "missing") {
    return "failed";
  }
  return "neutral";
}

function qualityIssueTypeText(issueType: string) {
  const labels: Record<string, string> = {
    MISSING_DAILY_BAR: "缺少日 K",
    STALE_DATA: "行情滞后",
  };
  return labels[issueType] ?? issueType;
}

export function InstrumentDetail({ accessToken, marketCode, symbol }: InstrumentDetailProps) {
  const [instrument, setInstrument] = useState<InstrumentRead | null>(null);
  const [dailyBars, setDailyBars] = useState<DailyBarRead[]>([]);
  const [dataFreshness, setDataFreshness] = useState<InstrumentDataFreshnessRead | null>(null);
  const [newsArticles, setNewsArticles] = useState<NewsArticleRead[]>([]);
  const [signals, setSignals] = useState<SignalRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    async function loadInstrument() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const [profile, nextNewsArticles, nextSignals] = await Promise.all([
          fetchInstrumentProfile(accessToken, marketCode, symbol),
          fetchNewsArticles(accessToken, { market: marketCode, symbol, limit: 5 }),
          fetchSignals(accessToken, { market: marketCode, symbol, limit: 5 }),
        ]);
        if (mounted) {
          setInstrument(profile.instrument);
          setDailyBars(profile.daily_bars);
          setDataFreshness(profile.data_freshness);
          setNewsArticles(nextNewsArticles);
          setSignals(nextSignals);
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "证券详情加载失败。",
          });
        }
      }
    }

    void loadInstrument();

    return () => {
      mounted = false;
    };
  }, [accessToken, marketCode, symbol]);

  return (
    <section className="flex flex-col gap-6">
      <Card className="bg-card/90 shadow-panel">
        <CardContent className="p-6">
          <Button asChild size="sm" variant="link">
            <Link href="/instruments">返回证券列表</Link>
          </Button>

          {state.status === "loading" ? (
            <div className="mt-6">
              <LoadingState>正在加载证券详情...</LoadingState>
            </div>
          ) : null}

          {state.status === "error" ? (
            <Alert className="mt-6" variant="destructive">
              <AlertDescription>{state.error}</AlertDescription>
            </Alert>
          ) : null}

          {state.status === "ready" && instrument ? (
            <>
              <div className="mt-5 flex flex-wrap items-start justify-between gap-4">
                <div>
                  <StatusPill tone="ok">{instrument.market.code}</StatusPill>
                  <h1 className="mt-4 text-3xl font-semibold text-foreground">
                    {instrument.symbol}
                  </h1>
                  <p className="mt-2 text-lg text-muted-foreground">{instrument.name}</p>
                </div>
                <div className="text-right text-sm text-muted-foreground">
                  <p className="font-medium text-foreground">{instrument.exchange.code}</p>
                  <p className="mt-1">{instrument.exchange.name}</p>
                </div>
              </div>

              <dl className="mt-6 grid gap-4 border-t border-border pt-5 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <dt className="text-xs font-semibold text-muted-foreground">
                    {fieldLabels.instrument_type}
                  </dt>
                  <dd className="mt-2 text-base font-semibold text-foreground">
                    {instrument.instrument_type}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-muted-foreground">
                    {fieldLabels.lot_size}
                  </dt>
                  <dd className="mt-2 text-base font-semibold text-foreground">
                    {instrument.lot_size}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-muted-foreground">
                    {fieldLabels.tick_size}
                  </dt>
                  <dd className="mt-2 text-base font-semibold text-foreground">
                    {instrument.tick_size}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-semibold text-muted-foreground">
                    {fieldLabels.listing_status}
                  </dt>
                  <dd className="mt-2 text-base font-semibold text-foreground">
                    {instrument.listing_status}
                  </dd>
                </div>
              </dl>
            </>
          ) : null}
        </CardContent>
      </Card>

      {instrument ? (
        <Card>
          <CardHeader className="p-5 pb-0">
            <h2 className="text-base font-semibold text-foreground">市场与交易所</h2>
          </CardHeader>
          <CardContent className="grid gap-4 p-5 md:grid-cols-2">
            <div className="text-sm leading-6 text-muted-foreground">
              <p className="font-medium text-foreground">{instrument.market.name}</p>
              <p>币种：{instrument.market.currency}</p>
              <p>时区：{instrument.market.timezone}</p>
            </div>
            <div className="text-sm leading-6 text-muted-foreground">
              <p className="font-medium text-foreground">{instrument.exchange.name}</p>
              <p>交易所代码：{instrument.exchange.code}</p>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {instrument && dataFreshness ? (
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground">行情更新</h2>
              <CardDescription className="mt-2">
                日 K、交易日历和质量检查的当前情况。
              </CardDescription>
            </div>
            <StatusPill tone={freshnessTone(dataFreshness.status)}>
              状态：{freshnessStatusText(dataFreshness.status)}
            </StatusPill>
          </CardHeader>

          <CardContent className="p-5">
          <dl className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <dt className="text-xs font-semibold text-muted-foreground">最新交易日</dt>
              <dd className="mt-2 font-medium text-foreground">
                最新交易日：{dataFreshness.latest_trade_date ?? "-"}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-muted-foreground">预期交易日</dt>
              <dd className="mt-2 font-medium text-foreground">
                预期交易日：{dataFreshness.expected_latest_trade_date ?? "-"}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-muted-foreground">行情来源</dt>
              <dd className="mt-2 font-medium text-foreground">
                行情来源：{dataFreshness.latest_provider_code ?? "-"}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-semibold text-muted-foreground">质量问题</dt>
              <dd className="mt-2 font-medium text-foreground">
                {dataFreshness.open_quality_issue_count} 个开放质量问题
              </dd>
            </div>
          </dl>

          {dataFreshness.quality_issue_types.length > 0 ? (
            <div className="mt-4 flex flex-wrap gap-2 text-sm text-muted-foreground">
              {dataFreshness.quality_issue_types.map((issueType) => (
                <Badge key={issueType} variant="secondary">
                  {qualityIssueTypeText(issueType)}
                </Badge>
              ))}
            </div>
          ) : null}
          </CardContent>
        </Card>
      ) : null}

      {instrument ? (
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground">策略信号</h2>
              <CardDescription className="mt-2">
                按当前市场和证券代码查询最近策略信号。
              </CardDescription>
            </div>
            <span className="text-sm text-muted-foreground">{signals.length} 条</span>
          </CardHeader>

          <CardContent className="p-5">
          {signals.length === 0 ? (
            <p className="rounded-md border border-border bg-muted/25 p-4 text-sm text-muted-foreground">
              暂无策略信号。
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              {signals.map((signal) => (
                <article className="rounded-md border border-border p-4" key={signal.id}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-foreground">
                          {signal.strategy_code}
                        </span>
                        <Badge variant="secondary">
                          {directionText(signal.direction)}
                        </Badge>
                        <Badge variant="secondary">{statusText(signal.status)}</Badge>
                      </div>
                      <p className="mt-2 text-sm leading-6 text-muted-foreground">
                        {signal.reason}
                      </p>
                    </div>
                    <Badge variant="outline">{signal.signal_date}</Badge>
                  </div>
                </article>
              ))}
            </div>
          )}
          </CardContent>
        </Card>
      ) : null}

      {instrument ? (
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground">关联新闻公告</h2>
              <CardDescription className="mt-2">
                按当前市场和证券代码查询最近新闻公告。
              </CardDescription>
            </div>
            <span className="text-sm text-muted-foreground">{newsArticles.length} 条</span>
          </CardHeader>

          <CardContent className="p-5">
          {newsArticles.length === 0 ? (
            <p className="rounded-md border border-border bg-muted/25 p-4 text-sm text-muted-foreground">
              暂无关联新闻公告。
            </p>
          ) : (
            <div className="flex flex-col gap-3">
              {newsArticles.map((article) => (
                <article className="rounded-md border border-border p-4" key={article.id}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h3 className="font-medium text-foreground">{article.title}</h3>
                      {article.summary ? (
                        <p className="mt-2 text-sm leading-6 text-muted-foreground">
                          {article.summary}
                        </p>
                      ) : null}
                    </div>
                    <Badge variant="outline">重要性 {article.importance}</Badge>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2 text-sm text-muted-foreground">
                    <Badge variant="secondary">{article.source.code}</Badge>
                    <Badge variant="secondary">{article.event_type}</Badge>
                  </div>
                </article>
              ))}
            </div>
          )}
          </CardContent>
        </Card>
      ) : null}

      {instrument ? (
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground">最近日 K</h2>
              <CardDescription className="mt-2">
                按交易日倒序展示近期行情记录。
              </CardDescription>
            </div>
            <span className="text-sm text-muted-foreground">{dailyBars.length} 条记录</span>
          </CardHeader>

          <CardContent className="p-5">
          {dailyBars.length === 0 ? (
            <p className="rounded-md border border-border bg-muted/25 p-4 text-sm text-muted-foreground">
              暂无日 K 数据。
            </p>
          ) : (
            <Table>
              <TableHeader className="bg-muted/45">
                <TableRow>
                  <TableHead>交易日</TableHead>
                  <TableHead>开盘</TableHead>
                  <TableHead>最高</TableHead>
                  <TableHead>最低</TableHead>
                  <TableHead>收盘</TableHead>
                  <TableHead>成交量</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {dailyBars.map((bar) => (
                  <TableRow key={bar.id}>
                    <TableCell className="font-medium text-foreground">{bar.trade_date}</TableCell>
                    <TableCell>{bar.open}</TableCell>
                    <TableCell>{bar.high}</TableCell>
                    <TableCell>{bar.low}</TableCell>
                    <TableCell className="font-medium text-foreground">收盘价：{bar.close}</TableCell>
                    <TableCell>成交量：{bar.volume}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          </CardContent>
        </Card>
      ) : null}
    </section>
  );
}
