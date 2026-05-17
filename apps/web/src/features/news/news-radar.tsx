"use client";

import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchNewsArticles } from "@/lib/api-client";
import type { NewsArticleRead } from "@/types/news";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type NewsRadarProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

type NewsFilters = {
  market?: string;
  symbol?: string;
  eventType?: string;
  limit: number;
};

const DEFAULT_FILTERS: NewsFilters = {
  limit: 50,
};

function formatDateTime(value: string) {
  return value.replace("T", " ").slice(0, 16);
}

function joinInstrumentLinks(article: NewsArticleRead) {
  return article.instrument_links.map((link) => `${link.market} / ${link.symbol}`).join("、");
}

function optionalFilter(value: string) {
  const trimmed = value.trim();
  return trimmed ? trimmed : undefined;
}

export function NewsRadar({ accessToken, showIntro = true }: NewsRadarProps) {
  const [articles, setArticles] = useState<NewsArticleRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [symbol, setSymbol] = useState("");
  const [eventType, setEventType] = useState("");

  async function loadArticles(filters: NewsFilters) {
    if (!accessToken) {
      return;
    }

    setState({ status: "loading" });
    try {
      const nextArticles = await fetchNewsArticles(accessToken, filters);
      setArticles(nextArticles);
      setState({ status: "ready" });
    } catch (error: unknown) {
      setState({
        status: "error",
        error: error instanceof Error ? error.message : "新闻公告加载失败。",
      });
    }
  }

  useEffect(() => {
    let mounted = true;

    async function loadInitialArticles() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextArticles = await fetchNewsArticles(accessToken, DEFAULT_FILTERS);
        if (mounted) {
          setArticles(nextArticles);
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "新闻公告加载失败。",
          });
        }
      }
    }

    void loadInitialArticles();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void loadArticles({
      symbol: optionalFilter(symbol),
      eventType: optionalFilter(eventType),
      limit: DEFAULT_FILTERS.limit,
    });
  }

  return (
    <section className="space-y-6">
      {showIntro ? (
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">消息观察</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">新闻公告</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                跟踪重点标的相关新闻、公告事件和重要性，辅助判断是否需要调整观察或交易计划。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">查看方式</p>
              <p className="mt-1">按证券和事件筛选</p>
              <p className="mt-1">用于投资记录</p>
            </div>
          </div>
        </div>
      ) : null}

      <form
        className="grid gap-3 rounded-lg border border-border bg-white p-4 shadow-sm md:grid-cols-[1fr_1fr_auto] md:items-end"
        onSubmit={handleSubmit}
      >
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          证券代码
          <Input
            onChange={(event) => setSymbol(event.target.value)}
            placeholder="例如：600000.SS"
            value={symbol}
          />
        </label>
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          事件类型
          <Input
            onChange={(event) => setEventType(event.target.value)}
            placeholder="例如：earnings"
            value={eventType}
          />
        </label>
        <Button type="submit">筛选</Button>
      </form>

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      {state.status === "loading" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          正在加载新闻公告...
        </div>
      ) : null}

      <div className="space-y-4">
        {articles.map((article) => (
          <article className="rounded-lg border border-border bg-white p-5 shadow-sm" key={article.id}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-foreground">{article.title}</h2>
                {article.summary ? (
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">{article.summary}</p>
                ) : null}
              </div>
              <span className="rounded-md border border-border px-2.5 py-1 text-sm text-muted-foreground">
                重要性 {article.importance}
              </span>
            </div>
            <div className="mt-4 flex flex-wrap gap-2 text-sm">
              <span className="rounded-md bg-muted px-2.5 py-1 text-muted-foreground">
                {article.source.code}
              </span>
              <span className="rounded-md bg-muted px-2.5 py-1 text-muted-foreground">
                {joinInstrumentLinks(article)}
              </span>
              <span className="rounded-md bg-muted px-2.5 py-1 text-muted-foreground">
                {article.event_type}
              </span>
              <span className="rounded-md bg-muted px-2.5 py-1 text-muted-foreground">
                {formatDateTime(article.published_at)}
              </span>
            </div>
          </article>
        ))}
      </div>

      {state.status === "ready" && articles.length === 0 ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          暂无新闻公告。
        </div>
      ) : null}
    </section>
  );
}
