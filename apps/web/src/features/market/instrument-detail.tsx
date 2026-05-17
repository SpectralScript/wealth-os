"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusPill } from "@/components/ui/status-pill";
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
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <Link className="text-sm font-medium text-primary" href="/instruments">
          返回证券列表
        </Link>

        {state.status === "loading" ? (
          <p className="mt-6 text-sm text-muted-foreground">正在加载证券详情...</p>
        ) : null}

        {state.status === "error" ? (
          <p className="mt-6 text-sm text-danger">{state.error}</p>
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
      </div>

      {instrument ? (
        <div className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-foreground">市场与交易所</h2>
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <div className="text-sm leading-6 text-muted-foreground">
              <p className="font-medium text-foreground">{instrument.market.name}</p>
              <p>币种：{instrument.market.currency}</p>
              <p>时区：{instrument.market.timezone}</p>
            </div>
            <div className="text-sm leading-6 text-muted-foreground">
              <p className="font-medium text-foreground">{instrument.exchange.name}</p>
              <p>交易所代码：{instrument.exchange.code}</p>
            </div>
          </div>
        </div>
      ) : null}

      {instrument && dataFreshness ? (
        <div className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-foreground">行情更新</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                日 K、交易日历和质量检查的当前情况。
              </p>
            </div>
            <StatusPill tone={freshnessTone(dataFreshness.status)}>
              状态：{freshnessStatusText(dataFreshness.status)}
            </StatusPill>
          </div>

          <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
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
                <span className="rounded-md bg-muted px-2.5 py-1" key={issueType}>
                  {qualityIssueTypeText(issueType)}
                </span>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      {instrument ? (
        <div className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-foreground">策略信号</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                按当前市场和证券代码查询最近策略信号。
              </p>
            </div>
            <span className="text-sm text-muted-foreground">{signals.length} 条</span>
          </div>

          {signals.length === 0 ? (
            <p className="mt-4 rounded-md border border-border bg-muted/25 p-4 text-sm text-muted-foreground">
              暂无策略信号。
            </p>
          ) : (
            <div className="mt-4 space-y-3">
              {signals.map((signal) => (
                <article className="rounded-md border border-border p-4" key={signal.id}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-foreground">
                          {signal.strategy_code}
                        </span>
                        <span className="rounded-md bg-muted px-2.5 py-1 text-sm text-muted-foreground">
                          {directionText(signal.direction)}
                        </span>
                        <span className="rounded-md bg-muted px-2.5 py-1 text-sm text-muted-foreground">
                          {statusText(signal.status)}
                        </span>
                      </div>
                      <p className="mt-2 text-sm leading-6 text-muted-foreground">
                        {signal.reason}
                      </p>
                    </div>
                    <span className="rounded-md border border-border px-2.5 py-1 text-sm text-muted-foreground">
                      {signal.signal_date}
                    </span>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {instrument ? (
        <div className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-foreground">关联新闻公告</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                按当前市场和证券代码查询最近新闻公告。
              </p>
            </div>
            <span className="text-sm text-muted-foreground">{newsArticles.length} 条</span>
          </div>

          {newsArticles.length === 0 ? (
            <p className="mt-4 rounded-md border border-border bg-muted/25 p-4 text-sm text-muted-foreground">
              暂无关联新闻公告。
            </p>
          ) : (
            <div className="mt-4 space-y-3">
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
                    <span className="rounded-md border border-border px-2.5 py-1 text-sm text-muted-foreground">
                      重要性 {article.importance}
                    </span>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2 text-sm text-muted-foreground">
                    <span className="rounded-md bg-muted px-2.5 py-1">{article.source.code}</span>
                    <span className="rounded-md bg-muted px-2.5 py-1">
                      {article.event_type}
                    </span>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {instrument ? (
        <div className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-foreground">最近日 K</h2>
              <p className="mt-2 text-sm text-muted-foreground">
                按交易日倒序展示近期行情记录。
              </p>
            </div>
            <span className="text-sm text-muted-foreground">{dailyBars.length} 条记录</span>
          </div>

          {dailyBars.length === 0 ? (
            <p className="mt-4 rounded-md border border-border bg-muted/25 p-4 text-sm text-muted-foreground">
              暂无日 K 数据。
            </p>
          ) : (
            <div className="mt-4 overflow-hidden rounded-md border border-border">
              <div className="grid grid-cols-[1fr_0.8fr_0.8fr_0.8fr_0.8fr_0.8fr] gap-3 border-b border-border bg-muted/35 px-4 py-3 text-xs font-semibold text-muted-foreground max-lg:hidden">
                <span>交易日</span>
                <span>开盘</span>
                <span>最高</span>
                <span>最低</span>
                <span>收盘</span>
                <span>成交量</span>
              </div>
              {dailyBars.map((bar) => (
                <article
                  className="grid gap-2 border-b border-border px-4 py-3 text-sm last:border-b-0 lg:grid-cols-[1fr_0.8fr_0.8fr_0.8fr_0.8fr_0.8fr] lg:gap-3"
                  key={bar.id}
                >
                  <span className="font-medium text-foreground">{bar.trade_date}</span>
                  <span className="text-muted-foreground">开盘：{bar.open}</span>
                  <span className="text-muted-foreground">最高：{bar.high}</span>
                  <span className="text-muted-foreground">最低：{bar.low}</span>
                  <span className="font-medium text-foreground">收盘价：{bar.close}</span>
                  <span className="text-muted-foreground">成交量：{bar.volume}</span>
                </article>
              ))}
            </div>
          )}
        </div>
      ) : null}
    </section>
  );
}
