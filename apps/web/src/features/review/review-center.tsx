"use client";

import { useEffect, useMemo, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import {
  createDailyReview,
  createTradeReview,
  fetchDailyReviews,
  fetchMistakeReviews,
  fetchMonthlyReviews,
  fetchPerformanceDaily,
  fetchPortfolios,
  fetchReviewOverview,
  fetchTrades,
  fetchTradeReviews,
  generateMonthlyReview,
} from "@/lib/api-client";
import type { TradeRead } from "@/types/order";
import type { PortfolioRead } from "@/types/portfolio";
import type {
  DailyReviewRead,
  MistakeReviewRead,
  MonthlyReviewRead,
  PerformanceDailyRead,
  ReviewOverviewRead,
  TradeReviewRead,
} from "@/types/review";

import { DailyReviewPanel, type DailyReviewForm } from "./daily-review-panel";
import { PerformanceAttributionPanel } from "./performance-attribution-panel";
import { formatLocalDate, monthEnd, monthStart, splitLines } from "./review-format";
import { ReviewOverviewPanel } from "./review-overview-panel";
import { ReviewPortfolioScope, ReviewWorkspaceFrame } from "./review-workspace-frame";
import { TradeReviewPanel, type TradeReviewForm } from "./trade-review-panel";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

export type ReviewWorkspace = "overview" | "journal" | "trades" | "performance";

type ReviewCenterProps = {
  accessToken: string | null;
  initialDailyReviews?: DailyReviewRead[];
  initialPerformance?: PerformanceDailyRead[];
  showIntro?: boolean;
  workspace?: ReviewWorkspace;
};

const initialDailyForm: DailyReviewForm = {
  marketSummary: "",
  disciplineScore: "",
  moodScore: "",
  keyDecisions: "",
  actionItems: "",
};

const initialTradeForm: TradeReviewForm = {
  tradeId: "",
  thesis: "",
  executionNotes: "",
  outcome: "win",
  lessons: "",
};

export function ReviewCenter({
  accessToken,
  initialDailyReviews = [],
  initialPerformance = [],
  showIntro = true,
  workspace = "overview",
}: ReviewCenterProps) {
  const currentDate = useMemo(() => new Date(), []);
  const reviewDate = useMemo(() => formatLocalDate(currentDate), [currentDate]);
  const periodStart = useMemo(() => monthStart(currentDate), [currentDate]);
  const periodEnd = useMemo(() => monthEnd(currentDate), [currentDate]);
  const [portfolios, setPortfolios] = useState<PortfolioRead[]>([]);
  const [selectedPortfolioId, setSelectedPortfolioId] = useState("");
  const [overview, setOverview] = useState<ReviewOverviewRead | null>(null);
  const [dailyReviews, setDailyReviews] = useState<DailyReviewRead[]>(initialDailyReviews);
  const [trades, setTrades] = useState<TradeRead[]>([]);
  const [tradeReviews, setTradeReviews] = useState<TradeReviewRead[]>([]);
  const [mistakeReviews, setMistakeReviews] = useState<MistakeReviewRead[]>([]);
  const [monthlyReviews, setMonthlyReviews] = useState<MonthlyReviewRead[]>([]);
  const [performanceItems, setPerformanceItems] = useState<PerformanceDailyRead[]>(initialPerformance);
  const [dailyForm, setDailyForm] = useState<DailyReviewForm>(initialDailyForm);
  const [tradeForm, setTradeForm] = useState<TradeReviewForm>(initialTradeForm);
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [actionError, setActionError] = useState<string | null>(null);
  const [monthlyMessage, setMonthlyMessage] = useState<string | null>(null);

  const filteredTrades = useMemo(
    () => trades.filter((trade) => trade.portfolio_id === selectedPortfolioId),
    [selectedPortfolioId, trades],
  );

  useEffect(() => {
    let mounted = true;

    async function loadReviewCenter() {
      if (!accessToken) {
        setState({ status: "idle" });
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
      return { ...current, tradeId: "" };
    });
  }, [selectedPortfolioId, trades]);

  useEffect(() => {
    let mounted = true;

    async function loadPortfolioReviews() {
      if (!accessToken || !selectedPortfolioId) {
        return;
      }
      try {
        const [nextOverview, nextReviews, nextPerformance, nextMonthly, nextMistakes] =
          await Promise.all([
            fetchReviewOverview(accessToken, {
              portfolioId: selectedPortfolioId,
              start: periodStart,
              end: periodEnd,
            }),
            fetchDailyReviews(accessToken, { portfolioId: selectedPortfolioId, limit: 20 }),
            fetchPerformanceDaily(accessToken, {
              portfolioId: selectedPortfolioId,
              attributionType: "total",
              limit: 20,
            }),
            fetchMonthlyReviews(accessToken, { portfolioId: selectedPortfolioId, limit: 12 }),
            fetchMistakeReviews(accessToken, { portfolioId: selectedPortfolioId, limit: 20 }),
          ]);
        if (!mounted) {
          return;
        }
        setOverview(nextOverview);
        setDailyReviews(nextReviews);
        setPerformanceItems(nextPerformance);
        setMonthlyReviews(nextMonthly);
        setMistakeReviews(nextMistakes);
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
  }, [accessToken, periodEnd, periodStart, selectedPortfolioId]);

  async function handleSaveDailyReview() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
    setActionError(null);
    try {
      const review = await createDailyReview(accessToken, {
        portfolio_id: selectedPortfolioId,
        review_date: reviewDate,
        market_summary: dailyForm.marketSummary,
        discipline_score: dailyForm.disciplineScore ? Number(dailyForm.disciplineScore) : null,
        mood_score: dailyForm.moodScore ? Number(dailyForm.moodScore) : null,
        key_decisions: splitLines(dailyForm.keyDecisions),
        action_items: splitLines(dailyForm.actionItems),
      });
      setDailyReviews((current) =>
        [review, ...current.filter((item) => item.id !== review.id)].sort((left, right) =>
          right.review_date.localeCompare(left.review_date),
        ),
      );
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
      setTradeReviews((current) =>
        [review, ...current.filter((item) => item.id !== review.id)].sort((left, right) =>
          right.review_date.localeCompare(left.review_date),
        ),
      );
      setTradeForm(initialTradeForm);
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "交易复盘保存失败。");
    }
  }

  async function handleGenerateMonthly() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
    setActionError(null);
    setMonthlyMessage(null);
    try {
      const report = await generateMonthlyReview(accessToken, {
        portfolio_id: selectedPortfolioId,
        year: currentDate.getFullYear(),
        month: currentDate.getMonth() + 1,
      });
      setMonthlyReviews((current) =>
        [report, ...current.filter((item) => item.id !== report.id)].sort((left, right) =>
          right.year === left.year ? right.month - left.month : right.year - left.year,
        ),
      );
      setMonthlyMessage("周期总结已生成。");
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "周期总结生成失败。");
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-muted-foreground">
          请先登录后查看复盘中心。
        </CardContent>
      </Card>
    );
  }

  const isReady = state.status === "ready";

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
            <StatusPill tone="ok">复盘治理</StatusPill>
            <h1 className="mt-4 text-3xl font-semibold text-foreground">复盘中心</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              统一管理复盘记录、交易归因、绩效分析和周期总结，形成可追溯的行为改进闭环。
            </p>
          </CardContent>
        </Card>
      ) : null}

      {actionError ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{actionError}</AlertDescription>
        </Alert>
      ) : null}
      {monthlyMessage ? (
        <Alert className="border-success/25 text-success">
          <AlertDescription>{monthlyMessage}</AlertDescription>
        </Alert>
      ) : null}
      {state.status === "loading" ? (
        <div className="rounded-md border border-border bg-muted/20 p-4 text-sm text-muted-foreground">
          正在加载复盘数据...
        </div>
      ) : null}
      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {workspace === "overview" ? (
        <ReviewWorkspaceFrame
          badge={<StatusPill tone={overview?.open_action_item_count ? "degraded" : "ok"}>{overview?.open_action_item_count ?? 0} 个待闭环事项</StatusPill>}
          description="集中呈现本期复盘覆盖、绩效摘要、错误数量和待闭环事项。"
          title="复盘总览"
        >
          <ReviewPortfolioScope
            onPortfolioChange={setSelectedPortfolioId}
            portfolios={portfolios}
            selectedPortfolioId={selectedPortfolioId}
          />
          <ReviewOverviewPanel overview={overview} isReady={isReady} />
        </ReviewWorkspaceFrame>
      ) : null}

      {workspace === "journal" ? (
        <ReviewWorkspaceFrame
          badge={<StatusPill tone="neutral">{dailyReviews.length} 条记录</StatusPill>}
          description="记录市场判断、执行纪律、情绪状态和改进动作。"
          title="每日复盘"
        >
          <ReviewPortfolioScope
            onPortfolioChange={setSelectedPortfolioId}
            portfolios={portfolios}
            selectedPortfolioId={selectedPortfolioId}
          />
          <DailyReviewPanel
            canSave={Boolean(selectedPortfolioId)}
            dailyReviews={dailyReviews}
            form={dailyForm}
            isReady={isReady}
            onFormChange={(patch) => setDailyForm((current) => ({ ...current, ...patch }))}
            onSaveDailyReview={handleSaveDailyReview}
          />
        </ReviewWorkspaceFrame>
      ) : null}

      {workspace === "trades" ? (
        <ReviewWorkspaceFrame
          badge={<StatusPill tone="neutral">{tradeReviews.length} 条交易复盘</StatusPill>}
          description="从成交事实进入行为归因，统一管理交易逻辑、执行偏差和错误沉淀。"
          title="交易归因"
        >
          <ReviewPortfolioScope
            onPortfolioChange={setSelectedPortfolioId}
            portfolios={portfolios}
            selectedPortfolioId={selectedPortfolioId}
          />
          <TradeReviewPanel
            isReady={isReady}
            mistakeReviews={mistakeReviews}
            onSaveTradeReview={handleSaveTradeReview}
            onTradeFormChange={(patch) => setTradeForm((current) => ({ ...current, ...patch }))}
            tradeForm={tradeForm}
            tradeReviews={tradeReviews}
            trades={filteredTrades}
          />
        </ReviewWorkspaceFrame>
      ) : null}

      {workspace === "performance" ? (
        <ReviewWorkspaceFrame
          badge={<StatusPill tone={performanceItems.length > 0 ? "ok" : "neutral"}>{performanceItems.length} 个交易日</StatusPill>}
          description="拆解收益率、盈亏、费用和周期总结，保持绩效结果可解释、可对账。"
          title="绩效分析"
        >
          <ReviewPortfolioScope
            onPortfolioChange={setSelectedPortfolioId}
            portfolios={portfolios}
            selectedPortfolioId={selectedPortfolioId}
          />
          <PerformanceAttributionPanel
            canGenerate={Boolean(selectedPortfolioId)}
            isReady={isReady}
            mistakeReviews={mistakeReviews}
            monthlyReviews={monthlyReviews}
            performanceItems={performanceItems}
            onGenerateMonthly={handleGenerateMonthly}
          />
        </ReviewWorkspaceFrame>
      ) : null}
    </section>
  );
}
