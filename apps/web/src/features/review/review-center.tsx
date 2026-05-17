"use client";

import { useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  createDailyReview,
  createTradeReview,
  fetchDailyReviews,
  fetchPerformanceDaily,
  fetchPortfolios,
  fetchTrades,
  fetchTradeReviews,
  generateMonthlyReview,
} from "@/lib/api-client";
import type { TradeRead } from "@/types/order";
import type { PortfolioRead } from "@/types/portfolio";
import type { DailyReviewRead, PerformanceDailyRead, TradeReviewRead } from "@/types/review";

type ReviewCenterProps = {
  accessToken: string | null;
  initialDailyReviews?: DailyReviewRead[];
  initialPerformance?: PerformanceDailyRead[];
  showIntro?: boolean;
};

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

const initialForm = {
  marketSummary: "",
  disciplineScore: "",
  moodScore: "",
  keyDecisions: "",
  actionItems: "",
};

const initialTradeForm = {
  tradeId: "",
  thesis: "",
  executionNotes: "",
  outcome: "win",
  lessons: "",
};

function formatLocalDate(value: Date) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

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
  showIntro = true,
}: ReviewCenterProps) {
  const currentDate = useMemo(() => new Date(), []);
  const reviewDate = useMemo(() => formatLocalDate(currentDate), [currentDate]);
  const [portfolios, setPortfolios] = useState<PortfolioRead[]>([]);
  const [selectedPortfolioId, setSelectedPortfolioId] = useState("");
  const [dailyReviews, setDailyReviews] = useState<DailyReviewRead[]>(initialDailyReviews);
  const [trades, setTrades] = useState<TradeRead[]>([]);
  const [tradeReviews, setTradeReviews] = useState<TradeReviewRead[]>([]);
  const [performanceItems, setPerformanceItems] = useState<PerformanceDailyRead[]>(initialPerformance);
  const [form, setForm] = useState(initialForm);
  const [tradeForm, setTradeForm] = useState(initialTradeForm);
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [actionError, setActionError] = useState<string | null>(null);
  const [monthlyMessage, setMonthlyMessage] = useState<string | null>(null);

  const latestPerformance = performanceItems[0];
  const filteredTrades = useMemo(
    () => trades.filter((trade) => trade.portfolio_id === selectedPortfolioId),
    [selectedPortfolioId, trades],
  );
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
        const [nextPortfolios, nextTrades, nextTradeReviews] = await Promise.all([
          fetchPortfolios(accessToken),
          fetchTrades(accessToken, { limit: 20 }),
          fetchTradeReviews(accessToken, { limit: 10 }),
        ]);
        if (!mounted) {
          return;
        }
        setPortfolios(nextPortfolios);
        setSelectedPortfolioId((current) => current || nextPortfolios[0]?.id || "");
        setTrades(nextTrades);
        setTradeReviews(nextTradeReviews);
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

  useEffect(() => {
    setTradeForm((current) => {
      if (!current.tradeId) {
        return current;
      }
      const selectedTrade = trades.find((trade) => trade.id === current.tradeId);
      if (selectedTrade && selectedTrade.portfolio_id === selectedPortfolioId) {
        return current;
      }
      return {
        ...current,
        tradeId: "",
      };
    });
  }, [selectedPortfolioId, trades]);

  useEffect(() => {
    let mounted = true;

    async function loadPortfolioReviews() {
      if (!accessToken || !selectedPortfolioId) {
        return;
      }
      try {
        const [nextReviews, nextPerformance] = await Promise.all([
          fetchDailyReviews(accessToken, { portfolioId: selectedPortfolioId, limit: 20 }),
          fetchPerformanceDaily(accessToken, {
            portfolioId: selectedPortfolioId,
            attributionType: "total",
            limit: 20,
          }),
        ]);
        if (!mounted) {
          return;
        }
        setDailyReviews(nextReviews);
        setPerformanceItems(nextPerformance);
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "复盘中心加载失败。",
          });
        }
      }
    }

    void loadPortfolioReviews();

    return () => {
      mounted = false;
    };
  }, [accessToken, selectedPortfolioId]);

  async function handleSaveDailyReview() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
    setActionError(null);
    try {
      const review = await createDailyReview(accessToken, {
        portfolio_id: selectedPortfolioId,
        review_date: reviewDate,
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

  async function handleSaveTradeReview() {
    if (!accessToken || !tradeForm.tradeId.trim()) {
      return;
    }
    setActionError(null);
    try {
      const review = await createTradeReview(accessToken, {
        trade_id: tradeForm.tradeId.trim(),
        review_date: reviewDate,
        thesis: tradeForm.thesis || null,
        execution_notes: tradeForm.executionNotes || null,
        outcome: tradeForm.outcome,
        lessons: splitLines(tradeForm.lessons),
      });
      setTradeReviews((current) => [
        review,
        ...current.filter((item) => item.id !== review.id),
      ].sort((left, right) => right.review_date.localeCompare(left.review_date)));
      setTradeForm(initialTradeForm);
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "单笔复盘保存失败。");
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
        year: currentDate.getFullYear(),
        month: currentDate.getMonth() + 1,
      });
      setMonthlyMessage("月报已生成");
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "月报生成失败。");
    }
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        {showIntro ? (
          <div>
            <h1 className="text-2xl font-semibold tracking-normal text-foreground">复盘中心</h1>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-muted-foreground">
              记录每日纪律、单笔教训和收益归因，形成交易后的学习闭环。
            </p>
          </div>
        ) : (
          <div />
        )}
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

      {portfolios.length > 0 ? (
        <div className="grid max-w-sm gap-2">
          <Label>组合</Label>
          <Select
            onValueChange={setSelectedPortfolioId}
            value={selectedPortfolioId}
          >
            <SelectTrigger aria-label="组合">
              <SelectValue placeholder="选择组合" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {portfolios.map((portfolio) => (
                  <SelectItem key={portfolio.id} value={portfolio.id}>
                    {portfolio.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <Card className="p-5">
          <h2 className="text-base font-semibold text-foreground">每日复盘</h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div className="grid gap-2 sm:col-span-2">
              <Label htmlFor="daily-market-summary">市场摘要</Label>
              <Textarea
                id="daily-market-summary"
                onChange={(event) => setForm((current) => ({
                  ...current,
                  marketSummary: event.target.value,
                }))}
                value={form.marketSummary}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="daily-discipline-score">纪律评分</Label>
              <Input
                id="daily-discipline-score"
                max={5}
                min={1}
                onChange={(event) => setForm((current) => ({
                  ...current,
                  disciplineScore: event.target.value,
                }))}
                type="number"
                value={form.disciplineScore}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="daily-mood-score">情绪评分</Label>
              <Input
                id="daily-mood-score"
                max={5}
                min={1}
                onChange={(event) => setForm((current) => ({
                  ...current,
                  moodScore: event.target.value,
                }))}
                type="number"
                value={form.moodScore}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="daily-key-decisions">关键决策</Label>
              <Input
                id="daily-key-decisions"
                onChange={(event) => setForm((current) => ({
                  ...current,
                  keyDecisions: event.target.value,
                }))}
                placeholder="用逗号或换行分隔"
                value={form.keyDecisions}
              />
            </div>
            <div className="grid gap-2">
              <Label htmlFor="daily-action-items">下一步</Label>
              <Input
                id="daily-action-items"
                onChange={(event) => setForm((current) => ({
                  ...current,
                  actionItems: event.target.value,
                }))}
                placeholder="用逗号或换行分隔"
                value={form.actionItems}
              />
            </div>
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
        <h2 className="text-base font-semibold text-foreground">单笔复盘</h2>
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div className="grid gap-2">
            <Label>选择成交</Label>
            <Select
              onValueChange={(value) => setTradeForm((current) => ({
                ...current,
                tradeId: value,
              }))}
              value={tradeForm.tradeId}
            >
              <SelectTrigger aria-label="选择成交">
                <SelectValue placeholder="选择最近成交" />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {filteredTrades.map((trade) => (
                    <SelectItem key={trade.id} value={trade.id}>
                      {trade.market} {trade.symbol} / {trade.side} / {trade.quantity} @ {trade.price}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          <div className="grid gap-2">
            <Label>交易结论</Label>
            <Select
              onValueChange={(value) => setTradeForm((current) => ({
                ...current,
                outcome: value,
              }))}
              value={tradeForm.outcome}
            >
              <SelectTrigger aria-label="交易结论">
                <SelectValue placeholder="选择交易结论" />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="win">盈利</SelectItem>
                  <SelectItem value="loss">亏损</SelectItem>
                  <SelectItem value="flat">持平</SelectItem>
                  <SelectItem value="process_error">流程错误</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          <div className="grid gap-2 lg:col-span-2">
            <Label htmlFor="trade-thesis">交易逻辑</Label>
            <Textarea
              id="trade-thesis"
              onChange={(event) => setTradeForm((current) => ({
                ...current,
                thesis: event.target.value,
              }))}
              value={tradeForm.thesis}
            />
          </div>
          <div className="grid gap-2 lg:col-span-2">
            <Label htmlFor="trade-execution-notes">执行复盘</Label>
            <Textarea
              id="trade-execution-notes"
              onChange={(event) => setTradeForm((current) => ({
                ...current,
                executionNotes: event.target.value,
              }))}
              value={tradeForm.executionNotes}
            />
          </div>
          <div className="grid gap-2 lg:col-span-2">
            <Label htmlFor="trade-lessons">经验教训</Label>
            <Input
              id="trade-lessons"
              onChange={(event) => setTradeForm((current) => ({
                ...current,
                lessons: event.target.value,
              }))}
              placeholder="用逗号或换行分隔"
              value={tradeForm.lessons}
            />
          </div>
        </div>
        <div className="mt-4">
          <Button disabled={!tradeForm.tradeId.trim()} onClick={handleSaveTradeReview} type="button">
            保存单笔复盘
          </Button>
        </div>
        {tradeReviews.length === 0 ? (
          <p className="mt-4 text-sm text-muted-foreground">暂无单笔复盘。</p>
        ) : (
          <div className="mt-4 divide-y divide-border">
            {tradeReviews.map((review) => (
              <article className="py-4 first:pt-0 last:pb-0" key={review.id}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <h3 className="text-sm font-semibold text-foreground">{review.trade_id}</h3>
                  <span className="text-xs text-muted-foreground">
                    {review.review_date} / {review.outcome}
                  </span>
                </div>
                <p className="mt-2 text-sm leading-6 text-muted-foreground">
                  {review.execution_notes || review.thesis || "未填写复盘。"}
                </p>
                {review.lessons.length > 0 ? (
                  <p className="mt-2 text-xs text-muted-foreground">
                    教训：{review.lessons.join("、")}
                  </p>
                ) : null}
              </article>
            ))}
          </div>
        )}
      </Card>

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
