"use client";

import { FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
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
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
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
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardContent className="p-4">
          <form onSubmit={handleSubmit}>
            <FieldGroup className="grid gap-3 md:grid-cols-[1fr_1fr_auto] md:items-end">
              <Field>
                <FieldLabel htmlFor="news-symbol">证券代码</FieldLabel>
                <Input
                  id="news-symbol"
                  onChange={(event) => setSymbol(event.target.value)}
                  placeholder="例如：600000.SS"
                  value={symbol}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="news-event-type">事件类型</FieldLabel>
                <Input
                  id="news-event-type"
                  onChange={(event) => setEventType(event.target.value)}
                  placeholder="例如：earnings"
                  value={eventType}
                />
              </Field>
              <Button type="submit">筛选</Button>
            </FieldGroup>
          </form>
        </CardContent>
      </Card>

      {state.status === "error" ? (
        <Alert variant="destructive">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {state.status === "loading" ? (
        <Card>
          <CardContent className="p-5">
            <LoadingState>正在加载新闻公告...</LoadingState>
          </CardContent>
        </Card>
      ) : null}

      <div className="flex flex-col gap-4">
        {articles.map((article) => (
          <Card key={article.id}>
            <CardHeader className="flex-row items-start justify-between gap-3 p-5">
              <div>
                <CardTitle className="text-lg">{article.title}</CardTitle>
                {article.summary ? (
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">{article.summary}</p>
                ) : null}
              </div>
              <Badge variant="outline">重要性 {article.importance}</Badge>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2 px-5 pb-5 pt-0 text-sm">
              <Badge variant="secondary">{article.source.code}</Badge>
              <Badge variant="secondary">{joinInstrumentLinks(article)}</Badge>
              <Badge variant="secondary">{article.event_type}</Badge>
              <Badge variant="secondary">{formatDateTime(article.published_at)}</Badge>
            </CardContent>
          </Card>
        ))}
      </div>

      {state.status === "ready" && articles.length === 0 ? (
        <Card>
          <CardContent className="p-5">
            <EmptyState>暂无新闻公告。</EmptyState>
          </CardContent>
        </Card>
      ) : null}
    </section>
  );
}
