"use client";

import { useEffect, useMemo, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { PageIntroCard } from "@/components/layout/page-intro-card";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  fetchBacktests,
  fetchInstrumentProfile,
  fetchInstruments,
  fetchMarketCalendar,
  fetchMarketRules,
  fetchMarketSessions,
  fetchMarkets,
  fetchNewsArticles,
  fetchSignals,
  fetchStrategies,
  fetchStrategyRuns,
  fetchWatchlists,
} from "@/lib/api-client";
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
import type { SignalRead, StrategyRead, StrategyRunRead } from "@/types/strategy";
import type { WatchlistRead } from "@/types/watchlist";

import { ResearchContextBar } from "./research-context-bar";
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

type ResearchSnapshot = {
  backtests: BacktestRunRead[];
  instruments: InstrumentListResponse;
  markets: MarketRead[];
  newsArticles: NewsArticleRead[];
  signals: SignalRead[];
  strategies: StrategyRead[];
  strategyRuns: StrategyRunRead[];
  watchlists: WatchlistRead[];
};

type MarketDetails = {
  calendarRows: MarketCalendarRead[];
  rules: MarketRuleRead[];
  sessions: MarketSessionRead[];
};

type SecurityContext = {
  articles: NewsArticleRead[];
  profile: InstrumentProfileRead;
  signals: SignalRead[];
};

function mergeSignalsById(signals: SignalRead[], prioritySignals: SignalRead[]): SignalRead[] {
  const seen = new Set<string>();
  return [...prioritySignals, ...signals].filter((signal) => {
    if (seen.has(signal.id)) {
      return false;
    }
    seen.add(signal.id);
    return true;
  });
}

async function fetchResearchSnapshot(
  accessToken: string,
  initialSignalId: string | null,
): Promise<ResearchSnapshot> {
  const [
    markets,
    instruments,
    watchlists,
    newsArticles,
    strategies,
    signals,
    highlightedSignals,
    strategyRuns,
    backtests,
  ] = await Promise.all([
    fetchMarkets(accessToken),
    fetchInstruments(accessToken, { limit: 8, offset: 0, sort: "market" }),
    fetchWatchlists(accessToken),
    fetchNewsArticles(accessToken, { limit: 8 }),
    fetchStrategies(accessToken),
    fetchSignals(accessToken, { status: "active", limit: 8 }),
    initialSignalId
      ? fetchSignals(accessToken, { id: initialSignalId, limit: 1 })
      : Promise.resolve([]),
    fetchStrategyRuns(accessToken, { limit: 5 }),
    fetchBacktests(accessToken, { limit: 5 }),
  ]);

  return {
    backtests,
    instruments,
    markets,
    newsArticles,
    signals: mergeSignalsById(signals, highlightedSignals),
    strategies,
    strategyRuns,
    watchlists,
  };
}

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

async function fetchSecurityContext(
  accessToken: string,
  marketCode: string,
  symbol: string,
  strategyCode: string,
): Promise<SecurityContext> {
  const [profile, articles, signals] = await Promise.all([
    fetchInstrumentProfile(accessToken, marketCode, symbol),
    fetchNewsArticles(accessToken, { market: marketCode, symbol, limit: 5 }),
    fetchSignals(accessToken, {
      market: marketCode,
      symbol,
      ...(strategyCode ? { strategyCode } : {}),
      limit: 5,
    }),
  ]);
  return { articles, profile, signals };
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
  const [selectedNewsArticles, setSelectedNewsArticles] = useState<NewsArticleRead[]>([]);
  const [selectedSignals, setSelectedSignals] = useState<SignalRead[]>([]);
  const [selectedMarketCode, setSelectedMarketCode] = useState("");
  const [selectedSymbol, setSelectedSymbol] = useState("");
  const [symbolInput, setSymbolInput] = useState("");
  const [selectedStrategyCode, setSelectedStrategyCode] = useState("");
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [profileState, setProfileState] = useState<ProfileState>({ status: "idle" });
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

  useEffect(() => {
    let mounted = true;

    async function loadResearchCenter() {
      if (!accessToken) {
        setState({ status: "idle" });
        return;
      }

      setState({ status: "loading" });
      try {
        const snapshot = await fetchResearchSnapshot(accessToken, initialSignalId);
        if (!mounted) {
          return;
        }
        setMarkets(snapshot.markets);
        setInstruments(snapshot.instruments);
        setWatchlists(snapshot.watchlists);
        setNewsArticles(snapshot.newsArticles);
        setStrategies(snapshot.strategies);
        setSignals(snapshot.signals);
        setStrategyRuns(snapshot.strategyRuns);
        setBacktests(snapshot.backtests);

        const highlightedSnapshotSignal = initialSignalId
          ? snapshot.signals.find((signal) => signal.id === initialSignalId) ?? null
          : null;
        const firstInstrument = snapshot.instruments.items[0] ?? null;
        const nextMarketCode =
          highlightedSnapshotSignal?.market ?? firstInstrument?.market.code ?? snapshot.markets[0]?.code ?? "";
        const nextSymbol = highlightedSnapshotSignal?.symbol ?? firstInstrument?.symbol ?? "";
        const nextStrategyCode = snapshot.strategies[0]?.code ?? "";
        const [nextMarketDetails, nextSecurityContext] = await Promise.all([
          nextMarketCode
            ? fetchSelectedMarketDetails(accessToken, nextMarketCode, researchMonth, researchDate)
            : Promise.resolve({ calendarRows: [], rules: [], sessions: [] }),
          nextMarketCode && nextSymbol
            ? fetchSecurityContext(accessToken, nextMarketCode, nextSymbol, nextStrategyCode)
            : Promise.resolve(null),
        ]);

        setSelectedMarketCode((current) => current || nextMarketCode);
        setSelectedSymbol((current) => current || nextSymbol);
        setSymbolInput((current) => current || nextSymbol);
        setSelectedStrategyCode((current) => current || nextStrategyCode);
        setMarketDetails(nextMarketDetails);
        if (nextSecurityContext) {
          setSelectedProfile(nextSecurityContext.profile);
          setSelectedNewsArticles(nextSecurityContext.articles);
          setSelectedSignals(nextSecurityContext.signals);
          setProfileState({ status: "ready" });
        }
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
  }, [accessToken, initialSignalId, researchDate, researchMonth]);

  useEffect(() => {
    let mounted = true;

    async function loadMarketDetails() {
      if (!accessToken || !effectiveMarketCode) {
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
  }, [accessToken, effectiveMarketCode, researchDate, researchMonth]);

  useEffect(() => {
    let mounted = true;

    async function loadSelectedSecurity() {
      if (!accessToken || !effectiveMarketCode || !effectiveSymbol) {
        setProfileState({ status: "idle" });
        return;
      }

      setProfileState({ status: "loading" });
      try {
        const securityContext = await fetchSecurityContext(
          accessToken,
          effectiveMarketCode,
          effectiveSymbol,
          effectiveStrategyCode,
        );
        if (mounted) {
          setSelectedProfile(securityContext.profile);
          setSelectedNewsArticles(securityContext.articles);
          setSelectedSignals(securityContext.signals);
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
  }, [accessToken, effectiveMarketCode, effectiveStrategyCode, effectiveSymbol]);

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
    <section className="flex flex-col gap-6">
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
          description="统一管理市场规则、标的范围、事件线索、策略信号和验证结果，让研究判断有依据、可追溯。"
          title="研究"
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

      {workspace === "overview" ? (
        <ResearchWorkspaceFrame
          badge={<StatusPill tone={signals.length > 0 ? "degraded" : "ok"}>{signals.length} 条活跃信号</StatusPill>}
          description="按研究对象统一呈现市场覆盖、标的范围、事件线索、策略信号和最近验证结果。"
          title="研究概览"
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
          description="统一维护交易日历、交易时段和规则版本，作为标的研究和策略验证的基础约束。"
          title="市场规则"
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

      {workspace === "instrument-pool" ? (
        <ResearchWorkspaceFrame
          badge={
            <StatusPill tone={freshnessTone(selectedProfile?.data_freshness.status)}>
              {freshnessText(selectedProfile?.data_freshness ?? null)}
            </StatusPill>
          }
          description="维护标的画像、行情新鲜度、候选标的和观察清单，明确研究对象范围。"
          title="标的管理"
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
          description="集中跟踪新闻公告、事件重要性和影响范围，形成可复核的事件线索。"
          title="事件监测"
        >
          {contextControls}
          <ResearchEventPanel
            articles={selectedNewsArticles.length > 0 ? selectedNewsArticles : newsArticles}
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
          description="集中管理策略信号、置信度、处理状态和进入交易前的候选动作。"
          title="信号管理"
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
          description="集中管理策略版本、运行记录和回测验证，形成信号进入交易前的研究证据。"
          title="策略验证"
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

    </section>
  );
}
