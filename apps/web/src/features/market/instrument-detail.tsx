"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { DataRecoveryActionGroup } from "@/components/layout/data-recovery-actions";
import { WorkspaceInfoTile, WorkspaceStatusTile } from "@/components/layout/workspace-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { fetchInstrumentProfile, fetchNewsArticles, fetchSignals } from "@/lib/api-client";
import type { DailyBarRead } from "@/types/market-data";
import type { InstrumentDataFreshnessRead, InstrumentRead } from "@/types/market";
import type { NewsArticleRead } from "@/types/news";
import type { SignalRead } from "@/types/strategy";

import {
  formatMarketMoney,
  formatMarketPercent,
  formatMarketPrice,
  formatMarketVolume,
  newsEventTypeText,
} from "./market-format";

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

function instrumentTypeText(type: string) {
  const labels: Record<string, string> = {
    bond: "债券",
    etf: "ETF",
    fund: "基金",
    index: "指数",
    stock: "股票",
  };
  return labels[type] ?? labels[type.toLowerCase()] ?? type;
}

function listingStatusText(status: string) {
  const labels: Record<string, string> = {
    delisted: "已退市",
    listed: "上市",
    paused: "暂停上市",
    suspended: "停牌",
  };
  return labels[status] ?? labels[status.toLowerCase()] ?? status;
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

function errorSummary(message: string) {
  return message.trim().replace(/[。.!！?？]+$/, "");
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
            error: error instanceof Error ? error.message : "标的详情加载失败。",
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
      <Card className="overflow-hidden bg-card/95 shadow-panel">
        <CardHeader className="flex flex-row items-start justify-between gap-4 border-b border-border/80 bg-muted/10 p-5 sm:p-6">
          <div className="min-w-0">
            <CardTitle className="text-xl">标的详情</CardTitle>
            <CardDescription className="mt-2 break-words leading-6">
              {marketCode} / {symbol} · 核对证券档案、行情质量、研究信号与关联事件。
            </CardDescription>
          </div>
          <Button asChild className="shrink-0" size="sm" variant="outline">
            <Link href="/research/instrument-pool">返回标的池</Link>
          </Button>
        </CardHeader>
        <CardContent className="p-5 sm:p-6">

          {state.status === "loading" ? (
            <LoadingState>正在加载标的详情...</LoadingState>
          ) : null}

          {state.status === "error" ? (
            <EmptyState
              actionItems={[
                { href: "/research/instrument-pool", label: "检查标的目录" },
                { href: "/data/runs", label: "查看数据同步", variant: "outline" },
              ]}
              actionsLabel="标的详情恢复路径"
              title="无法加载标的详情"
            >
              {errorSummary(state.error)}。请核对市场代码和证券代码；若标的应当存在，再检查主数据同步记录。
            </EmptyState>
          ) : null}

          {state.status === "ready" && instrument ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-4">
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

              <div className="mt-6 grid gap-4 border-t border-border pt-5 sm:grid-cols-2 lg:grid-cols-4">
                <WorkspaceInfoTile
                  label={fieldLabels.instrument_type}
                  value={instrumentTypeText(instrument.instrument_type)}
                />
                <WorkspaceInfoTile
                  label={fieldLabels.lot_size}
                  value={String(instrument.lot_size)}
                />
                <WorkspaceInfoTile label={fieldLabels.tick_size} value={instrument.tick_size} />
                <WorkspaceInfoTile
                  label={fieldLabels.listing_status}
                  value={listingStatusText(instrument.listing_status)}
                />
              </div>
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
            <WorkspaceInfoTile
              detail={`币种：${instrument.market.currency}；时区：${instrument.market.timezone}`}
              label="市场"
              value={instrument.market.name}
            />
            <WorkspaceInfoTile
              detail={`交易所代码：${instrument.exchange.code}`}
              label="交易所"
              value={instrument.exchange.name}
            />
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
          <div className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <WorkspaceInfoTile
              label="最新交易日"
              value={`最新交易日：${dataFreshness.latest_trade_date ?? "-"}`}
            />
            <WorkspaceInfoTile
              label="预期交易日"
              value={`预期交易日：${dataFreshness.expected_latest_trade_date ?? "-"}`}
            />
            <WorkspaceInfoTile
              label="行情来源"
              value={`行情来源：${dataFreshness.latest_provider_code ?? "-"}`}
            />
            <WorkspaceStatusTile
              detail={`${dataFreshness.open_quality_issue_count} 个开放质量问题`}
              label="质量问题"
              status={freshnessStatusText(dataFreshness.status)}
              tone={freshnessTone(dataFreshness.status)}
            />
          </div>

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
                按当前市场和标的代码查询最近策略信号。
              </CardDescription>
            </div>
            <span className="text-sm text-muted-foreground">{signals.length} 条</span>
          </CardHeader>

          <CardContent className="p-5">
          {signals.length === 0 ? (
            <EmptyState title="暂无策略信号"
              action={
                <EmptyActionGroup label="标的策略信号恢复路径">
                  <Button asChild size="sm">
                    <Link href="/research/signal-desk">查看信号台</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/instrument-pool">管理标的池</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              暂无策略信号。先确认标的仍在观察池，再回到策略验证生成可复查的低频交易依据。
            </EmptyState>
          ) : (
            <div className="flex flex-col gap-3">
              {signals.map((signal) => (
                <Card className="shadow-none" key={signal.id}>
                  <CardContent className="p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-medium text-foreground">
                            {signal.strategy_code}
                          </span>
                          <Badge variant="secondary">
                            {directionText(signal.direction)}
                          </Badge>
                          <Badge variant="secondary">
                            置信度 {formatMarketPercent(signal.confidence)}
                          </Badge>
                          <Badge variant="secondary">{statusText(signal.status)}</Badge>
                        </div>
                        <p className="mt-2 text-sm leading-6 text-muted-foreground">
                          {signal.reason}
                        </p>
                      </div>
                      <Badge variant="outline">{signal.signal_date}</Badge>
                    </div>
                  </CardContent>
                </Card>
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
                按当前市场和标的代码查询最近新闻公告。
              </CardDescription>
            </div>
            <span className="text-sm text-muted-foreground">{newsArticles.length} 条</span>
          </CardHeader>

          <CardContent className="p-5">
          {newsArticles.length === 0 ? (
            <EmptyState title="暂无关联新闻公告"
              action={
                <EmptyActionGroup label="标的新闻公告恢复路径">
                  <Button asChild size="sm">
                    <Link href="/research/event-radar">查看事件监测</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/data/runs">同步事件数据</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              暂无关联新闻公告。先同步公告和新闻，再到事件监测核对是否有业绩、监管或行业催化。
            </EmptyState>
          ) : (
            <div className="flex flex-col gap-3">
              {newsArticles.map((article) => (
                <Card className="shadow-none" key={article.id}>
                  <CardContent className="p-4">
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
                      <Badge variant="secondary">{newsEventTypeText(article.event_type)}</Badge>
                    </div>
                  </CardContent>
                </Card>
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
            <EmptyState title="暂无日 K 数据"
              action={
                <DataRecoveryActionGroup
                  groupLabel="标的日 K 数据恢复路径"
                  primaryLabel="同步行情数据"
                  secondaryHref="/research/instrument-pool"
                  secondaryLabel="查看标的池"
                />
              }
            >
              暂无日 K 数据。先同步行情数据，确认复权、停牌和成交量完整后，再回到标的画像判断近期趋势。
            </EmptyState>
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
                  <TableHead>成交额</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {dailyBars.map((bar) => (
                  <TableRow key={bar.id}>
                    <TableCell className="font-medium text-foreground">{bar.trade_date}</TableCell>
                    <TableCell>开盘：{formatMarketPrice(bar.open)}</TableCell>
                    <TableCell>最高：{formatMarketPrice(bar.high)}</TableCell>
                    <TableCell>最低：{formatMarketPrice(bar.low)}</TableCell>
                    <TableCell className="font-medium text-foreground">
                      收盘价：{formatMarketPrice(bar.close)}
                    </TableCell>
                    <TableCell>成交量：{formatMarketVolume(bar.volume)}</TableCell>
                    <TableCell>成交额：{formatMarketMoney(bar.amount)}</TableCell>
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
