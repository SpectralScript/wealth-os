"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  createDailyReview,
  fetchDailyReviews,
  fetchPerformanceDaily,
  fetchPortfolios,
  generateMonthlyReview,
} from "@/lib/api-client";
import type { PortfolioRead } from "@/types/portfolio";
import type { DailyReviewRead, PerformanceDailyRead } from "@/types/review";

type ReviewCenterProps = {
  accessToken: string | null;
  initialDailyReviews?: DailyReviewRead[];
  initialPerformance?: PerformanceDailyRead[];
};

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

const today = "2026-05-17";

const initialForm = {
  marketSummary: "",
  disciplineScore: "",
  moodScore: "",
  keyDecisions: "",
  actionItems: "",
};

function formatPercent(value: string) {
  return `${(Number(value) * 100).toFixed(2)}%`;
}

function splitLines(value: string) {
  return value
    .split(/\n|,/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function ReviewCenter({
  accessToken,
  initialDailyReviews = [],
  initialPerformance = [],
}: ReviewCenterProps) {
  const [portfolios, setPortfolios] = useState<PortfolioRead[]>([]);
  const [dailyReviews, setDailyReviews] = useState<DailyReviewRead[]>(initialDailyReviews);
  const [performanceItems, setPerformanceItems] = useState<PerformanceDailyRead[]>(initialPerformance);
  const [form, setForm] = useState(initialForm);
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [actionError, setActionError] = useState<string | null>(null);
  const [monthlyMessage, setMonthlyMessage] = useState<string | null>(null);

  const selectedPortfolioId = portfolios[0]?.id ?? dailyReviews[0]?.portfolio_id ?? "";
  const latestPerformance = performanceItems[0];
  const totalRealizedPnl = useMemo(
    () => performanceItems.reduce((total, item) => total + Number(item.realized_pnl), 0),
    [performanceItems],
  );

  useEffect(() => {
    let mounted = true;

    async function loadReviewCenter() {
      if (!accessToken) {
        setState({ status: "ready" });
        return;
      }
      setState({ status: "loading" });
      try {
        const nextPortfolios = await fetchPortfolios(accessToken);
        const portfolioId = nextPortfolios[0]?.id;
        const [nextReviews, nextPerformance] = portfolioId
          ? await Promise.all([
              fetchDailyReviews(accessToken, { portfolioId, limit: 20 }),
              fetchPerformanceDaily(accessToken, {
                portfolioId,
                attributionType: "total",
                limit: 20,
              }),
            ])
          : [[], []];
        if (!mounted) {
          return;
        }
        setPortfolios(nextPortfolios);
        setDailyReviews(nextReviews);
        setPerformanceItems(nextPerformance);
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "复盘中心加载失败。",
          });
        }
      }
    }

    void loadReviewCenter();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  async function handleSaveDailyReview() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
    setActionError(null);
    try {
      const review = await createDailyReview(accessToken, {
        portfolio_id: selectedPortfolioId,
        review_date: today,
        market_summary: form.marketSummary,
        discipline_score: form.disciplineScore ? Number(form.disciplineScore) : null,
        mood_score: form.moodScore ? Number(form.moodScore) : null,
        key_decisions: splitLines(form.keyDecisions),
        action_items: splitLines(form.actionItems),
      });
      setDailyReviews((current) => [
        review,
        ...current.filter((item) => item.id !== review.id),
      ].sort((left, right) => right.review_date.localeCompare(left.review_date)));
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "每日复盘保存失败。");
    }
  }

  async function handleGenerateMonthly() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
    setActionError(null);
    setMonthlyMessage(null);
    try {
      await generateMonthlyReview(accessToken, {
        portfolio_id: selectedPortfolioId,
        year: 2026,
        month: 5,
      });
      setMonthlyMessage("月报已生成");
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "月报生成失败。");
    }
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-normal text-foreground">复盘中心</h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">
            记录每日纪律、单笔教训和收益归因，形成交易后的学习闭环。
          </p>
        </div>
        <Button disabled={!selectedPortfolioId} onClick={handleGenerateMonthly} type="button">
          生成月报
        </Button>
      </div>

      {state.status === "error" ? (
        <Card className="border-destructive/30 p-4 text-sm text-destructive">{state.error}</Card>
      ) : null}
      {actionError ? (
        <Card className="border-destructive/30 p-4 text-sm text-destructive">{actionError}</Card>
      ) : null}
      {monthlyMessage ? (
        <Card className="border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-700">
          {monthlyMessage}
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <Card className="p-5">
          <h2 className="text-base font-semibold text-foreground">每日复盘</h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="sm:col-span-2">
              <span className="text-sm font-medium text-foreground">市场摘要</span>
              <textarea
                className="mt-2 min-h-24 w-full rounded-md border border-border bg-white px-3 py-2 text-sm outline-none focus:border-primary"
                onChange={(event) => setForm((current) => ({
                  ...current,
                  marketSummary: event.target.value,
                }))}
                value={form.marketSummary}
              />
            </label>
            <label>
              <span className="text-sm font-medium text-foreground">纪律评分</span>
              <input
                className="mt-2 w-full rounded-md border border-border bg-white px-3 py-2 text-sm outline-none focus:border-primary"
                max={5}
                min={1}
                onChange={(event) => setForm((current) => ({
                  ...current,
                  disciplineScore: event.target.value,
                }))}
                type="number"
                value={form.disciplineScore}
              />
            </label>
            <label>
              <span className="text-sm font-medium text-foreground">情绪评分</span>
              <input
                className="mt-2 w-full rounded-md border border-border bg-white px-3 py-2 text-sm outline-none focus:border-primary"
                max={5}
                min={1}
                onChange={(event) => setForm((current) => ({
                  ...current,
                  moodScore: event.target.value,
                }))}
                type="number"
                value={form.moodScore}
              />
            </label>
            <label>
              <span className="text-sm font-medium text-foreground">关键决策</span>
              <input
                className="mt-2 w-full rounded-md border border-border bg-white px-3 py-2 text-sm outline-none focus:border-primary"
                onChange={(event) => setForm((current) => ({
                  ...current,
                  keyDecisions: event.target.value,
                }))}
                placeholder="用逗号或换行分隔"
                value={form.keyDecisions}
              />
            </label>
            <label>
              <span className="text-sm font-medium text-foreground">下一步</span>
              <input
                className="mt-2 w-full rounded-md border border-border bg-white px-3 py-2 text-sm outline-none focus:border-primary"
                onChange={(event) => setForm((current) => ({
                  ...current,
                  actionItems: event.target.value,
                }))}
                placeholder="用逗号或换行分隔"
                value={form.actionItems}
              />
            </label>
          </div>
          <div className="mt-4">
            <Button disabled={!selectedPortfolioId} onClick={handleSaveDailyReview} type="button">
              保存每日复盘
            </Button>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="text-base font-semibold text-foreground">收益归因</h2>
          {latestPerformance ? (
            <div className="mt-4 space-y-4">
              <div>
                <p className="text-xs text-muted-foreground">最近日收益率</p>
                <p className="mt-1 text-3xl font-semibold text-foreground">
                  {formatPercent(latestPerformance.return_rate)}
                </p>
              </div>
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div>
                  <p className="text-muted-foreground">已实现盈亏</p>
                  <p className="font-semibold text-foreground">{latestPerformance.realized_pnl}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">累计已实现</p>
                  <p className="font-semibold text-foreground">{totalRealizedPnl.toFixed(4)}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">未实现盈亏</p>
                  <p className="font-semibold text-foreground">{latestPerformance.unrealized_pnl}</p>
                </div>
                <div>
                  <p className="text-muted-foreground">费用</p>
                  <p className="font-semibold text-foreground">{latestPerformance.fee}</p>
                </div>
              </div>
            </div>
          ) : (
            <p className="mt-4 text-sm text-muted-foreground">暂无收益归因数据。</p>
          )}
        </Card>
      </div>

      <Card className="p-5">
        <h2 className="text-base font-semibold text-foreground">历史复盘</h2>
        {dailyReviews.length === 0 ? (
          <p className="mt-4 text-sm text-muted-foreground">暂无每日复盘。</p>
        ) : (
          <div className="mt-4 divide-y divide-border">
            {dailyReviews.map((review) => (
              <article className="py-4 first:pt-0 last:pb-0" key={review.id}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h3 className="text-sm font-semibold text-foreground">{review.review_date}</h3>
                  <span className="text-xs text-muted-foreground">
                    纪律 {review.discipline_score ?? "-"} / 情绪 {review.mood_score ?? "-"}
                  </span>
                </div>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">
                  {review.market_summary || "未填写摘要。"}
                </p>
                {review.action_items.length > 0 ? (
                  <p className="mt-2 text-xs text-muted-foreground">
                    下一步：{review.action_items.join("、")}
                  </p>
                ) : null}
              </article>
            ))}
          </div>
        )}
      </Card>
    </section>
  );
}
