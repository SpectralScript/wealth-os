"use client";

import { useEffect, useMemo, useState } from "react";
import { startOfYear, subMonths, subYears } from "date-fns";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import {
  getWorkflowWorkspaceDefinition,
  workflowDefinitions,
} from "@/components/layout/workflow-definitions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import { StatusPill } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  captureLedgerSnapshot,
  createDailyReview,
  createMistakeReview,
  createTradeReview,
  fetchDailyReviews,
  fetchLedgerSnapshots,
  fetchMistakeReviews,
  fetchMonthlyReviews,
  fetchPerformanceAnalytics,
  fetchPerformanceDaily,
  fetchReviewOverview,
  fetchReviewWorkspaceOverview,
  fetchTradeReviews,
  generateMonthlyReview,
  rebuildPerformanceDaily,
} from "@/lib/api/review";
import { fetchPortfolios } from "@/lib/api/portfolio";
import { fetchTrades } from "@/lib/api/trading";
import type { TradeRead } from "@/types/order";
import type { PortfolioRead } from "@/types/portfolio";
import type {
  DailyReviewRead,
  LedgerSnapshotRead,
  MistakeReviewRead,
  MonthlyReviewRead,
  PerformanceAnalyticsRead,
  PerformanceDailyRead,
  ReviewOverviewRead,
  TradeReviewRead,
} from "@/types/review";

import { DailyReviewPanel, type DailyReviewForm } from "./daily-review-panel";
import {
  PerformanceAttributionPanel,
  type PerformanceRange,
} from "./performance-attribution-panel";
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
  initialTradeId?: string | null;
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
  mistakeSeverity: "medium",
  mistakeType: "execution_delay",
};

function mergeTradesById(trades: TradeRead[], priorityTrades: TradeRead[]): TradeRead[] {
  const seen = new Set<string>();
  return [...priorityTrades, ...trades].filter((trade) => {
    if (seen.has(trade.id)) {
      return false;
    }
    seen.add(trade.id);
    return true;
  });
}

export function ReviewCenter({
  accessToken,
  initialDailyReviews = [],
  initialPerformance = [],
  initialTradeId = null,
  showIntro = true,
  workspace = "overview",
}: ReviewCenterProps) {
  const { notify } = useNotifications();
  const currentDate = useMemo(() => new Date(), []);
  const reviewDate = useMemo(() => formatLocalDate(currentDate), [currentDate]);
  const periodStart = useMemo(() => monthStart(currentDate), [currentDate]);
  const periodEnd = useMemo(() => monthEnd(currentDate), [currentDate]);
  const [analyticsRange, setAnalyticsRange] = useState<PerformanceRange>("1Y");
  const analyticsStart = useMemo(
    () => performanceRangeStart(currentDate, analyticsRange),
    [analyticsRange, currentDate],
  );
  const analyticsEnd = useMemo(() => formatLocalDate(currentDate), [currentDate]);
  const [portfolios, setPortfolios] = useState<PortfolioRead[]>([]);
  const [selectedPortfolioId, setSelectedPortfolioId] = useState("");
  const [overview, setOverview] = useState<ReviewOverviewRead | null>(null);
  const [dailyReviews, setDailyReviews] = useState<DailyReviewRead[]>(initialDailyReviews);
  const [trades, setTrades] = useState<TradeRead[]>([]);
  const [tradeReviews, setTradeReviews] = useState<TradeReviewRead[]>([]);
  const [mistakeReviews, setMistakeReviews] = useState<MistakeReviewRead[]>([]);
  const [monthlyReviews, setMonthlyReviews] = useState<MonthlyReviewRead[]>([]);
  const [performanceItems, setPerformanceItems] = useState<PerformanceDailyRead[]>(initialPerformance);
  const [performanceAnalytics, setPerformanceAnalytics] =
    useState<PerformanceAnalyticsRead | null>(null);
  const [ledgerSnapshots, setLedgerSnapshots] = useState<LedgerSnapshotRead[]>([]);
  const [performanceRebuildDate, setPerformanceRebuildDate] = useState(reviewDate);
  const [dailyForm, setDailyForm] = useState<DailyReviewForm>(initialDailyForm);
  const [tradeForm, setTradeForm] = useState<TradeReviewForm>(initialTradeForm);
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [isRebuildingPerformance, setIsRebuildingPerformance] = useState(false);
  const [isCapturingLedgerSnapshot, setIsCapturingLedgerSnapshot] = useState(false);
  const [isAnalyticsLoading, setIsAnalyticsLoading] = useState(false);

  const filteredTrades = useMemo(
    () => trades.filter((trade) => trade.portfolio_id === selectedPortfolioId),
    [selectedPortfolioId, trades],
  );
  const normalizedInitialTradeId = initialTradeId?.trim() ?? "";

  useEffect(() => {
    let mounted = true;

    async function loadReviewCenter() {
      if (!accessToken) {
        setState({ status: "idle" });
        return;
      }
      setState({ status: "loading" });
      try {
        try {
          const projection = await fetchReviewWorkspaceOverview(accessToken, {
            workspace,
            initialTradeId: normalizedInitialTradeId || undefined,
            start: periodStart,
            end: periodEnd,
            analyticsStart: periodStart,
            analyticsEnd: periodEnd,
          });
          if (!mounted) {
            return;
          }
          setPortfolios(projection.portfolios);
          setSelectedPortfolioId(projection.selected_portfolio_id ?? "");
          setTrades(projection.trades);
          setState({ status: "ready" });
          return;
        } catch {
          // 兼容尚未部署 workspace projection 的旧 API。
        }
        const [nextPortfolios, recentTrades, initialTrades, nextTradeReviews] = await Promise.all([
          fetchPortfolios(accessToken),
          fetchTrades(accessToken, { limit: 20 }),
          normalizedInitialTradeId
            ? fetchTrades(accessToken, { id: normalizedInitialTradeId, limit: 1 })
            : Promise.resolve([]),
          fetchTradeReviews(accessToken, { limit: 10 }),
        ]);
        if (!mounted) {
          return;
        }
        const nextTrades = mergeTradesById(recentTrades, initialTrades);
        setPortfolios(nextPortfolios);
        const initialTrade = normalizedInitialTradeId
          ? nextTrades.find((trade) => trade.id === normalizedInitialTradeId)
          : undefined;
        setSelectedPortfolioId(
          (current) => current || initialTrade?.portfolio_id || nextPortfolios[0]?.id || "",
        );
        setTrades(nextTrades);
        setTradeReviews(nextTradeReviews);
        if (initialTrade) {
          setTradeForm((current) => ({
            ...current,
            tradeId: initialTrade.id,
          }));
        }
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "复盘数据加载失败。",
          });
        }
      }
    }

    void loadReviewCenter();

    return () => {
      mounted = false;
    };
  }, [
    accessToken,
    normalizedInitialTradeId,
    periodEnd,
    periodStart,
    workspace,
  ]);

  useEffect(() => {
    if (!normalizedInitialTradeId || trades.length === 0) {
      return;
    }

    const initialTrade = trades.find((trade) => trade.id === normalizedInitialTradeId);
    if (!initialTrade) {
      return;
    }

    setSelectedPortfolioId(initialTrade.portfolio_id);
    setTradeForm((current) =>
      current.tradeId === initialTrade.id ? current : { ...current, tradeId: initialTrade.id },
    );
  }, [normalizedInitialTradeId, trades]);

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
      setIsAnalyticsLoading(workspace === "performance");
      try {
        try {
          const projection = await fetchReviewWorkspaceOverview(accessToken, {
            workspace,
            portfolioId: selectedPortfolioId,
            start: periodStart,
            end: periodEnd,
            analyticsStart,
            analyticsEnd,
          });
          if (!mounted) {
            return;
          }
          setOverview(projection.overview);
          setDailyReviews(projection.daily_reviews);
          setTrades((current) => mergeTradesById(projection.trades, current));
          setTradeReviews(projection.trade_reviews);
          setMistakeReviews(projection.mistake_reviews);
          setPerformanceItems(projection.performance_items);
          setMonthlyReviews(projection.monthly_reviews);
          setPerformanceAnalytics(projection.performance_analytics);
          setLedgerSnapshots(projection.ledger_snapshots);
          return;
        } catch {
          // 旧 API 回退到原有资源查询，避免部署窗口内阻断复盘。
        }
        const [
          nextOverview,
          nextReviews,
          nextPerformance,
          nextMonthly,
          nextMistakes,
          nextAnalytics,
          nextLedgerSnapshots,
        ] =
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
            workspace === "performance"
              ? fetchPerformanceAnalytics(accessToken, {
                  portfolioId: selectedPortfolioId,
                  start: analyticsStart,
                  end: analyticsEnd,
                })
              : Promise.resolve(null),
            workspace === "performance"
              ? fetchLedgerSnapshots(accessToken, {
                  portfolioId: selectedPortfolioId,
                  limit: 100,
                })
              : Promise.resolve([]),
          ]);
        if (!mounted) {
          return;
        }
        setOverview(nextOverview);
        setDailyReviews(nextReviews);
        setPerformanceItems(nextPerformance);
        setMonthlyReviews(nextMonthly);
        setMistakeReviews(nextMistakes);
        setPerformanceAnalytics(nextAnalytics);
        setLedgerSnapshots(nextLedgerSnapshots);
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "复盘数据加载失败。",
          });
        }
      } finally {
        if (mounted) {
          setIsAnalyticsLoading(false);
        }
      }
    }

    void loadPortfolioReviews();

    return () => {
      mounted = false;
    };
  }, [
    accessToken,
    analyticsEnd,
    analyticsStart,
    periodEnd,
    periodStart,
    selectedPortfolioId,
    workspace,
  ]);

  async function handleSaveDailyReview() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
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
      notify({
        message: error instanceof Error ? error.message : "每日复盘保存失败。",
        variant: "error",
      });
    }
  }

  async function handleSaveTradeReview() {
    if (!accessToken || !tradeForm.tradeId.trim()) {
      return;
    }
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
      if (tradeForm.outcome === "process_error" && selectedPortfolioId) {
        const lessons = splitLines(tradeForm.lessons);
        const mistake = await createMistakeReview(accessToken, {
          portfolio_id: selectedPortfolioId,
          trade_review_id: review.id,
          mistake_type: tradeForm.mistakeType,
          severity: tradeForm.mistakeSeverity,
          description:
            tradeForm.executionNotes || tradeForm.thesis || "交易复盘记录了一项流程错误。",
          root_cause: tradeForm.thesis || null,
          prevention: lessons.length > 0 ? lessons.join("、") : null,
          occurred_on: reviewDate,
        });
        setMistakeReviews((current) => [
          mistake,
          ...current.filter((item) => item.id !== mistake.id),
        ]);
      }
      setTradeForm({ ...initialTradeForm, tradeId: review.trade_id });
      notify({ message: "交易复盘已保存。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "交易复盘保存失败。",
        variant: "error",
      });
    }
  }

  async function handleGenerateMonthly() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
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
      notify({ message: "周期总结已生成。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "周期总结生成失败。",
        variant: "error",
      });
    }
  }

  async function handleRebuildPerformance() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
    setIsRebuildingPerformance(true);
    try {
      const performance = await rebuildPerformanceDaily(accessToken, {
        portfolio_id: selectedPortfolioId,
        performance_date: performanceRebuildDate,
      });
      setPerformanceItems((current) =>
        [performance, ...current.filter((item) => item.id !== performance.id)].sort(
          (left, right) =>
            right.performance_date.localeCompare(left.performance_date),
        ),
      );
      const [nextOverview, nextAnalytics, nextLedgerSnapshots] = await Promise.all([
        fetchReviewOverview(accessToken, {
          portfolioId: selectedPortfolioId,
          start: periodStart,
          end: periodEnd,
        }),
        fetchPerformanceAnalytics(accessToken, {
          portfolioId: selectedPortfolioId,
          start: analyticsStart,
          end: analyticsEnd,
        }),
        fetchLedgerSnapshots(accessToken, {
          portfolioId: selectedPortfolioId,
          limit: 100,
        }),
      ]);
      setOverview(nextOverview);
      setPerformanceAnalytics(nextAnalytics);
      setLedgerSnapshots(nextLedgerSnapshots);
      notify({
        message:
          performanceRebuildDate === reviewDate
            ? "今日绩效已从收盘行情和账本快照重建。"
            : `${performanceRebuildDate} 绩效已从历史账本快照重建。`,
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "所选日期绩效重建失败。",
        variant: "error",
      });
    } finally {
      setIsRebuildingPerformance(false);
    }
  }

  async function handleCaptureLedgerSnapshot() {
    if (!accessToken || !selectedPortfolioId) {
      return;
    }
    setIsCapturingLedgerSnapshot(true);
    try {
      const snapshot = await captureLedgerSnapshot(accessToken, {
        portfolio_id: selectedPortfolioId,
        snapshot_date: reviewDate,
      });
      setLedgerSnapshots((current) =>
        [snapshot, ...current.filter((item) => item.id !== snapshot.id)].sort((left, right) =>
          right.snapshot_date === left.snapshot_date
            ? right.generation - left.generation
            : right.snapshot_date.localeCompare(left.snapshot_date),
        ),
      );
      notify({ message: "今日账户、持仓和批次账本已冻结。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "今日账本快照生成失败。",
        variant: "error",
      });
    } finally {
      setIsCapturingLedgerSnapshot(false);
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6">
          <LoginRequiredState>请先登录后查看复盘。</LoginRequiredState>
        </CardContent>
      </Card>
    );
  }

  const isReady = state.status === "ready";

  return (
    <PageStack>
      {showIntro ? (
        <PageIntroCard
          actionItems={[
            { href: "/reviews/periodic", label: "进入每日复盘" },
            { href: "/reviews/decisions", label: "查看交易复盘" },
            { href: "/reviews/attribution", label: "查看绩效分析" },
          ]}
          actionsLabel="复盘快捷入口"
          description={workflowDefinitions.reviews.description}
          title={workflowDefinitions.reviews.title}
        />
      ) : null}

      {state.status === "loading" ? (
        <LoadingState>正在加载复盘数据...</LoadingState>
      ) : null}
      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {workspace === "overview" ? (
        <ReviewWorkspaceFrame
          badge={<StatusPill tone={overview?.open_action_item_count ? "degraded" : "ok"}>{overview?.open_action_item_count ?? 0} 个待完成事项</StatusPill>}
          description={getWorkflowWorkspaceDefinition("reviews", workspace).description}
          title={getWorkflowWorkspaceDefinition("reviews", workspace).label}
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
          description={getWorkflowWorkspaceDefinition("reviews", workspace).description}
          title={getWorkflowWorkspaceDefinition("reviews", workspace).label}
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
          description={getWorkflowWorkspaceDefinition("reviews", workspace).description}
          title={getWorkflowWorkspaceDefinition("reviews", workspace).label}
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
          description={getWorkflowWorkspaceDefinition("reviews", workspace).description}
          title={getWorkflowWorkspaceDefinition("reviews", workspace).label}
        >
          <ReviewPortfolioScope
            onPortfolioChange={setSelectedPortfolioId}
            portfolios={portfolios}
            selectedPortfolioId={selectedPortfolioId}
          />
          <PerformanceAttributionPanel
            analytics={performanceAnalytics}
            analyticsRange={analyticsRange}
            canGenerate={Boolean(selectedPortfolioId && performanceItems.length > 0)}
            isAnalyticsLoading={isAnalyticsLoading}
            isCapturingLedgerSnapshot={isCapturingLedgerSnapshot}
            isReady={isReady}
            ledgerSnapshots={ledgerSnapshots}
            mistakeReviews={mistakeReviews}
            monthlyReviews={monthlyReviews}
            performanceItems={performanceItems}
            performanceRebuildDate={performanceRebuildDate}
            isRebuilding={isRebuildingPerformance}
            onCaptureLedgerSnapshot={handleCaptureLedgerSnapshot}
            onPerformanceRebuildDateChange={setPerformanceRebuildDate}
            onRebuildDaily={handleRebuildPerformance}
            onGenerateMonthly={handleGenerateMonthly}
            onAnalyticsRangeChange={setAnalyticsRange}
          />
        </ReviewWorkspaceFrame>
      ) : null}
    </PageStack>
  );
}

function performanceRangeStart(currentDate: Date, range: PerformanceRange) {
  if (range === "ALL") {
    return "1900-01-01";
  }
  if (range === "YTD") {
    return formatLocalDate(startOfYear(currentDate));
  }
  if (range === "1M") {
    return formatLocalDate(subMonths(currentDate, 1));
  }
  if (range === "3M") {
    return formatLocalDate(subMonths(currentDate, 3));
  }
  return formatLocalDate(subYears(currentDate, 1));
}
