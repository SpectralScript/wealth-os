"use client";

import { useEffect, useMemo, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import {
  getWorkflowWorkspaceDefinition,
  workflowDefinitions,
} from "@/components/layout/workflow-definitions";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  fetchInstrumentProfile,
  fetchMarketCalendar,
  fetchMarketRules,
  fetchMarketSessions,
} from "@/lib/api/market";
import {
  fetchNewsArticles,
  fetchResearchDataContext,
  fetchResearchOverview,
  fetchSignals,
  fetchStrategies,
} from "@/lib/api/research";
import type { BacktestRunRead } from "@/types/backtest";
import type {
  InstrumentListResponse,
  InstrumentProfileRead,
  MarketCalendarRead,
  MarketRead,
  MarketRuleRead,
  MarketSessionRead,
} from "@/types/market";
import type { NewsArticleRead } from "@/types/news";
import type { ResearchDataContextRead } from "@/types/research";
import type { SignalRead, StrategyRead, StrategyRunRead } from "@/types/strategy";
import type { WatchlistRead } from "@/types/watchlist";

import { ResearchContextBar } from "./research-context-bar";
import { ResearchDataContextPanel } from "./research-data-context-panel";
import { ResearchEventPanel } from "./research-event-panel";
import { currentIsoMonth, freshnessText, freshnessTone, todayIsoDate } from "./research-format";
import { ResearchMarketPanel } from "./research-market-panel";
import { ResearchOverviewPanel } from "./research-overview-panel";
import { ResearchSecurityPanel } from "./research-security-panel";
import { ResearchSignalPanel } from "./research-signal-panel";
import { ResearchStrategyPanel } from "./research-strategy-panel";
import { ResearchWorkspaceFrame } from "./research-workspace-frame";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type ProfileState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

export type ResearchWorkspace =
  | "overview"
  | "market-rules"
  | "data-context"
  | "instrument-pool"
  | "event-radar"
  | "signal-desk"
  | "strategy-validation";

type ResearchCenterProps = {
  accessToken: string | null;
  initialSignalId?: string | null;
  showIntro?: boolean;
  workspace?: ResearchWorkspace;
};

type MarketDetails = {
  calendarRows: MarketCalendarRead[];
  rules: MarketRuleRead[];
  sessions: MarketSessionRead[];
};

async function fetchSelectedMarketDetails(
  accessToken: string,
  marketCode: string,
  month: string,
  tradeDate: string,
): Promise<MarketDetails> {
  const [calendarRows, rules, sessions] = await Promise.all([
    fetchMarketCalendar(accessToken, marketCode, { month }),
    fetchMarketRules(accessToken, marketCode, { tradeDate }),
    fetchMarketSessions(accessToken, marketCode),
  ]);
  return { calendarRows, rules, sessions };
}

export function ResearchCenter({
  accessToken,
  initialSignalId = null,
  showIntro = true,
  workspace = "overview",
}: ResearchCenterProps) {
  const [markets, setMarkets] = useState<MarketRead[]>([]);
  const [instruments, setInstruments] = useState<InstrumentListResponse>({
    items: [],
    total: 0,
    limit: 8,
    offset: 0,
    has_next: false,
  });
  const [watchlists, setWatchlists] = useState<WatchlistRead[]>([]);
  const [newsArticles, setNewsArticles] = useState<NewsArticleRead[]>([]);
  const [strategies, setStrategies] = useState<StrategyRead[]>([]);
  const [signals, setSignals] = useState<SignalRead[]>([]);
  const [strategyRuns, setStrategyRuns] = useState<StrategyRunRead[]>([]);
  const [backtests, setBacktests] = useState<BacktestRunRead[]>([]);
  const [marketDetails, setMarketDetails] = useState<MarketDetails>({
    calendarRows: [],
    rules: [],
    sessions: [],
  });
  const [selectedProfile, setSelectedProfile] = useState<InstrumentProfileRead | null>(null);
  const [dataContext, setDataContext] = useState<ResearchDataContextRead | null>(null);
  const [selectedNewsArticles, setSelectedNewsArticles] = useState<NewsArticleRead[]>([]);
  const [selectedSignals, setSelectedSignals] = useState<SignalRead[]>([]);
  const [selectedMarketCode, setSelectedMarketCode] = useState("");
  const [selectedSymbol, setSelectedSymbol] = useState("");
  const [symbolInput, setSymbolInput] = useState("");
  const [selectedStrategyCode, setSelectedStrategyCode] = useState("");
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [dataContextState, setDataContextState] = useState<LoadState>({ status: "idle" });
  const [profileState, setProfileState] = useState<ProfileState>({ status: "idle" });
  const [eventSearchPending, setEventSearchPending] = useState(false);
  const [eventSearchApplied, setEventSearchApplied] = useState(false);
  const researchMonth = useMemo(() => currentIsoMonth(), []);
  const researchDate = useMemo(() => todayIsoDate(), []);
  const effectiveMarketCode =
    selectedMarketCode || instruments.items[0]?.market.code || markets[0]?.code || "";
  const effectiveSymbol = selectedSymbol || instruments.items[0]?.symbol || "";
  const effectiveStrategyCode = selectedStrategyCode || strategies[0]?.code || "";
  const selectedMarket =
    markets.find((market) => market.code === effectiveMarketCode) ?? markets[0] ?? null;
  const highlightedSignal = initialSignalId
    ? (selectedSignals.find((signal) => signal.id === initialSignalId) ??
      signals.find((signal) => signal.id === initialSignalId) ??
      null)
    : null;
  const activeSignals =
    highlightedSignal && !selectedSignals.some((signal) => signal.id === highlightedSignal.id)
      ? signals
      : selectedSignals.length > 0
        ? selectedSignals
        : signals;

  async function handleEventSearch(query: string) {
    if (!accessToken) return;
    setEventSearchPending(true);
    try {
      const articles = await fetchNewsArticles(accessToken, {
        market: effectiveMarketCode,
        symbol: effectiveSymbol,
        limit: 20,
        ...(query ? { q: query } : {}),
      });
      setSelectedNewsArticles(articles);
      setEventSearchApplied(true);
      setProfileState({ status: "ready" });
    } catch (error: unknown) {
      setProfileState({
        status: "error",
        error: error instanceof Error ? error.message : "事件证据检索失败。",
      });
    } finally {
      setEventSearchPending(false);
    }
  }

  useEffect(() => {
    let mounted = true;

    async function loadResearchCenter() {
      if (!accessToken) {
        setState({ status: "idle" });
        return;
      }

      setState({ status: "loading" });
      try {
        const snapshot = await fetchResearchOverview(accessToken, {
          highlightedSignalId: initialSignalId,
        });
        if (!mounted) {
          return;
        }
        setMarkets(snapshot.markets);
        setInstruments(snapshot.instruments);
        setWatchlists(snapshot.watchlists);
        setNewsArticles(snapshot.news_articles);
        setStrategies(snapshot.strategies);
        setSignals(snapshot.signals);
        setStrategyRuns(snapshot.strategy_runs);
        setBacktests(snapshot.backtests);

        const highlightedSnapshotSignal = initialSignalId
          ? snapshot.signals.find((signal) => signal.id === initialSignalId) ?? null
          : null;
        const firstInstrument = snapshot.instruments.items[0] ?? null;
        const nextMarketCode =
          highlightedSnapshotSignal?.market ?? firstInstrument?.market.code ?? snapshot.markets[0]?.code ?? "";
        const nextSymbol = highlightedSnapshotSignal?.symbol ?? firstInstrument?.symbol ?? "";
        const nextStrategyCode = snapshot.strategies[0]?.code ?? "";
        setSelectedMarketCode((current) => current || nextMarketCode);
        setSelectedSymbol((current) => current || nextSymbol);
        setSymbolInput((current) => current || nextSymbol);
        setSelectedStrategyCode((current) => current || nextStrategyCode);
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "研究数据加载失败。",
          });
        }
      }
    }

    void loadResearchCenter();

    return () => {
      mounted = false;
    };
  }, [accessToken, initialSignalId]);

  useEffect(() => {
    let mounted = true;

    async function loadMarketDetails() {
      if (workspace !== "market-rules" || !accessToken || !effectiveMarketCode) {
        return;
      }

      try {
        const details = await fetchSelectedMarketDetails(
          accessToken,
          effectiveMarketCode,
          researchMonth,
          researchDate,
        );
        if (mounted) {
          setMarketDetails(details);
        }
      } catch {
        if (mounted) {
          setMarketDetails({ calendarRows: [], rules: [], sessions: [] });
        }
      }
    }

    void loadMarketDetails();

    return () => {
      mounted = false;
    };
  }, [accessToken, effectiveMarketCode, researchDate, researchMonth, workspace]);

  useEffect(() => {
    let mounted = true;

    async function loadDataContext() {
      if (workspace !== "data-context" || !accessToken || state.status !== "ready") {
        setDataContextState({ status: "idle" });
        return;
      }

      setDataContextState({ status: "loading" });
      setDataContext(null);
      try {
        const context = await fetchResearchDataContext(accessToken, {
          symbol: effectiveSymbol || null,
        });
        if (mounted) {
          setDataContext(context);
          setDataContextState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setDataContext(null);
          setDataContextState({
            status: "error",
            error: error instanceof Error ? error.message : "研究数据证据加载失败。",
          });
        }
      }
    }

    void loadDataContext();

    return () => {
      mounted = false;
    };
  }, [accessToken, effectiveSymbol, state.status, workspace]);

  useEffect(() => {
    let mounted = true;

    async function loadSelectedSecurity() {
      if (
        !accessToken ||
        !effectiveMarketCode ||
        !effectiveSymbol ||
        !["instrument-pool", "event-radar", "signal-desk"].includes(workspace)
      ) {
        setProfileState({ status: "idle" });
        return;
      }

      setProfileState({ status: "loading" });
      try {
        const profile =
          workspace === "instrument-pool"
            ? await fetchInstrumentProfile(accessToken, effectiveMarketCode, effectiveSymbol)
            : null;
        const articles =
          workspace === "event-radar"
            ? await fetchNewsArticles(accessToken, {
                market: effectiveMarketCode,
                symbol: effectiveSymbol,
                limit: 5,
              })
            : [];
        const workspaceSignals =
          workspace === "signal-desk"
            ? await fetchSignals(accessToken, {
                market: effectiveMarketCode,
                symbol: effectiveSymbol,
                ...(effectiveStrategyCode ? { strategyCode: effectiveStrategyCode } : {}),
                limit: 5,
              })
            : [];
        if (mounted) {
          setSelectedProfile(profile);
          setSelectedNewsArticles(articles);
          if (workspace === "event-radar") setEventSearchApplied(false);
          setSelectedSignals(workspaceSignals);
          setProfileState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setSelectedProfile(null);
          setSelectedNewsArticles([]);
          setSelectedSignals([]);
          setProfileState({
            status: "error",
            error: error instanceof Error ? error.message : "标的画像加载失败。",
          });
        }
      }
    }

    void loadSelectedSecurity();

    return () => {
      mounted = false;
    };
  }, [accessToken, effectiveMarketCode, effectiveStrategyCode, effectiveSymbol, workspace]);

  function handleMarketChange(marketCode: string) {
    setSelectedMarketCode(marketCode);
  }

  function handleLocateSecurity() {
    setSelectedSymbol(symbolInput.trim());
  }

  function handleSelectInstrument(marketCode: string, symbol: string) {
    setSelectedMarketCode(marketCode);
    setSelectedSymbol(symbol);
    setSymbolInput(symbol);
  }

  async function handleStrategiesChanged(strategyCode: string) {
    const nextStrategies = await fetchStrategies(accessToken);
    setStrategies(nextStrategies);
    if (nextStrategies.some((strategy) => strategy.code === strategyCode)) {
      setSelectedStrategyCode(strategyCode);
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6">
          <LoginRequiredState>请先登录后查看研究。</LoginRequiredState>
        </CardContent>
      </Card>
    );
  }

  const isReady = state.status === "ready";
  const contextControls = (
    <ResearchContextBar
      markets={markets}
      onLocateSecurity={handleLocateSecurity}
      onMarketChange={handleMarketChange}
      onStrategyChange={setSelectedStrategyCode}
      onSymbolInputChange={setSymbolInput}
      selectedMarketCode={effectiveMarketCode}
      selectedStrategyCode={effectiveStrategyCode}
      strategies={strategies}
      symbolInput={symbolInput}
    />
  );

  return (
    <PageStack>
      {showIntro ? (
        <PageIntroCard
          actionItems={[
            { href: "/research/signal-desk", label: "查看信号台" },
            { href: "/research/instrument-pool", label: "管理标的池" },
            { href: "/research/strategy-validation", label: "验证策略" },
          ]}
          actionsLabel="研究快捷入口"
          aside={(
            <>
              <p className="font-medium text-foreground">活跃信号</p>
              <p className="mt-1 text-xl font-semibold text-foreground">{signals.length}</p>
            </>
          )}
          description={workflowDefinitions.research.description}
          title={workflowDefinitions.research.title}
        />
      ) : null}

      {state.status === "loading" ? (
        <LoadingState>正在加载研究数据...</LoadingState>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {profileState.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{profileState.error}</AlertDescription>
        </Alert>
      ) : null}

      {dataContextState.status === "loading" ? (
        <LoadingState>正在加载宏观与资金流证据...</LoadingState>
      ) : null}

      {dataContextState.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{dataContextState.error}</AlertDescription>
        </Alert>
      ) : null}

      {workspace === "overview" ? (
        <ResearchWorkspaceFrame
          badge={<StatusPill tone={signals.length > 0 ? "degraded" : "ok"}>{signals.length} 条活跃信号</StatusPill>}
          description={getWorkflowWorkspaceDefinition("research", workspace).description}
          title={getWorkflowWorkspaceDefinition("research", workspace).label}
        >
          {contextControls}
          <ResearchOverviewPanel
            articles={newsArticles}
            backtests={backtests}
            instruments={instruments.items}
            markets={markets}
            signals={signals}
            strategies={strategies}
            watchlists={watchlists}
          />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "market-rules" ? (
        <ResearchWorkspaceFrame
          badge={<StatusPill tone={marketDetails.rules.length > 0 ? "ok" : "neutral"}>{marketDetails.rules.length} 条规则</StatusPill>}
          description={getWorkflowWorkspaceDefinition("research", workspace).description}
          title={getWorkflowWorkspaceDefinition("research", workspace).label}
        >
          {contextControls}
          <ResearchMarketPanel
            calendarRows={marketDetails.calendarRows}
            markets={markets}
            rules={marketDetails.rules}
            selectedMarket={selectedMarket}
            sessions={marketDetails.sessions}
          />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "data-context" ? (
        <ResearchWorkspaceFrame
          badge={
            <StatusPill
              tone={
                (dataContext?.open_quality_issue_count ?? 0) > 0
                  ? "degraded"
                  : dataContext
                    ? "ok"
                    : "neutral"
              }
            >
              {(dataContext?.macro_records.length ?? 0) +
                (dataContext?.money_flow_records.length ?? 0)}{" "}
              条证据
            </StatusPill>
          }
          description={getWorkflowWorkspaceDefinition("research", workspace).description}
          title={getWorkflowWorkspaceDefinition("research", workspace).label}
        >
          {contextControls}
          <ResearchDataContextPanel context={dataContext} />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "instrument-pool" ? (
        <ResearchWorkspaceFrame
          badge={
            <StatusPill tone={freshnessTone(selectedProfile?.data_freshness.status)}>
              {freshnessText(selectedProfile?.data_freshness ?? null)}
            </StatusPill>
          }
          description={getWorkflowWorkspaceDefinition("research", workspace).description}
          title={getWorkflowWorkspaceDefinition("research", workspace).label}
        >
          {contextControls}
          <ResearchSecurityPanel
            instruments={instruments.items}
            onSelectInstrument={handleSelectInstrument}
            profile={selectedProfile}
            watchlists={watchlists}
          />
          {isReady && instruments.total > instruments.items.length ? (
            <Alert>
              <AlertDescription>
                当前只展示前 {instruments.items.length} 个候选标的，可通过研究上下文中的标的代码定位完整画像。
              </AlertDescription>
            </Alert>
          ) : null}
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "event-radar" ? (
        <ResearchWorkspaceFrame
          badge={
            <StatusPill tone={newsArticles.length > 0 ? "degraded" : "neutral"}>
              {newsArticles.length} 条事件
            </StatusPill>
          }
          description={getWorkflowWorkspaceDefinition("research", workspace).description}
          title={getWorkflowWorkspaceDefinition("research", workspace).label}
        >
          {contextControls}
          <ResearchEventPanel
            articles={
              eventSearchApplied
                ? selectedNewsArticles
                : selectedNewsArticles.length > 0
                  ? selectedNewsArticles
                  : newsArticles
            }
            onSearch={handleEventSearch}
            searching={eventSearchPending}
          />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "signal-desk" ? (
        <ResearchWorkspaceFrame
          badge={
            <StatusPill tone={activeSignals.length > 0 ? "degraded" : "ok"}>
              {activeSignals.length} 条信号
            </StatusPill>
          }
          description={getWorkflowWorkspaceDefinition("research", workspace).description}
          title={getWorkflowWorkspaceDefinition("research", workspace).label}
        >
          {contextControls}
          <ResearchSignalPanel highlightedSignalId={initialSignalId} signals={activeSignals} />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "strategy-validation" ? (
        <ResearchWorkspaceFrame
          badge={
            <StatusPill tone={strategies.length > 0 ? "ok" : "neutral"}>
              {strategies.length} 个策略
            </StatusPill>
          }
          description={getWorkflowWorkspaceDefinition("research", workspace).description}
          title={getWorkflowWorkspaceDefinition("research", workspace).label}
        >
          {contextControls}
          <ResearchStrategyPanel
            accessToken={accessToken}
            backtests={backtests}
            onStrategiesChanged={handleStrategiesChanged}
            runs={strategyRuns}
            selectedMarketCode={effectiveMarketCode}
            selectedStrategyCode={effectiveStrategyCode}
            selectedSymbol={effectiveSymbol}
            strategies={strategies}
          />
        </ResearchWorkspaceFrame>
      ) : null}

    </PageStack>
  );
}
