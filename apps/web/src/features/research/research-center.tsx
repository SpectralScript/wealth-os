"use client";

import { useEffect, useMemo, useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import {
  getWorkflowWorkspaceDefinition,
  workflowDefinitions,
} from "@/components/layout/workflow-definitions";
import { Alert, AlertDescription } from "@/components/ui/alert";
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
} from "@/lib/api/research";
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
import type { WatchlistRead } from "@/types/watchlist";

import { ResearchContextBar } from "./research-context-bar";
import { ResearchDataContextPanel } from "./research-data-context-panel";
import { ResearchEventPanel } from "./research-event-panel";
import { currentIsoMonth, freshnessText, freshnessTone, todayIsoDate } from "./research-format";
import { ResearchMarketPanel } from "./research-market-panel";
import { ResearchOverviewPanel } from "./research-overview-panel";
import { ResearchSecurityPanel } from "./research-security-panel";
import { ResearchStrategyPanel } from "./research-strategy-retirement-panel";
import { ResearchWorkspaceFrame } from "./research-workspace-frame";

type LoadState =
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

export function ResearchCenter({
  accessToken,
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
  const [marketDetails, setMarketDetails] = useState<MarketDetails>({
    calendarRows: [],
    rules: [],
    sessions: [],
  });
  const [selectedProfile, setSelectedProfile] = useState<InstrumentProfileRead | null>(null);
  const [dataContext, setDataContext] = useState<ResearchDataContextRead | null>(null);
  const [selectedNewsArticles, setSelectedNewsArticles] = useState<NewsArticleRead[]>([]);
  const [selectedMarketCode, setSelectedMarketCode] = useState("");
  const [selectedSymbol, setSelectedSymbol] = useState("");
  const [symbolInput, setSymbolInput] = useState("");
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [detailState, setDetailState] = useState<LoadState>({ status: "idle" });
  const [eventSearchPending, setEventSearchPending] = useState(false);
  const [eventSearchApplied, setEventSearchApplied] = useState(false);
  const researchMonth = useMemo(() => currentIsoMonth(), []);
  const researchDate = useMemo(() => todayIsoDate(), []);
  const effectiveMarketCode =
    selectedMarketCode || instruments.items[0]?.market.code || markets[0]?.code || "";
  const effectiveSymbol = selectedSymbol || instruments.items[0]?.symbol || "";
  const selectedMarket =
    markets.find((market) => market.code === effectiveMarketCode) ?? markets[0] ?? null;

  useEffect(() => {
    let mounted = true;
    if (!accessToken) {
      setState({ status: "idle" });
      return () => {
        mounted = false;
      };
    }
    setState({ status: "loading" });
    void fetchResearchOverview(accessToken)
      .then((snapshot) => {
        if (!mounted) return;
        setMarkets(snapshot.markets);
        setInstruments(snapshot.instruments);
        setWatchlists(snapshot.watchlists);
        setNewsArticles(snapshot.news_articles);
        const firstInstrument = snapshot.instruments.items[0];
        setSelectedMarketCode((value) => value || firstInstrument?.market.code || snapshot.markets[0]?.code || "");
        setSelectedSymbol((value) => value || firstInstrument?.symbol || "");
        setSymbolInput((value) => value || firstInstrument?.symbol || "");
        setState({ status: "ready" });
      })
      .catch((error: unknown) => {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "研究数据加载失败。",
          });
        }
      });
    return () => {
      mounted = false;
    };
  }, [accessToken]);

  useEffect(() => {
    let mounted = true;
    if (!accessToken || state.status !== "ready") {
      return () => {
        mounted = false;
      };
    }
    setDetailState({ status: "loading" });
    const request =
      workspace === "market-rules" && effectiveMarketCode
        ? Promise.all([
            fetchMarketCalendar(accessToken, effectiveMarketCode, { month: researchMonth }),
            fetchMarketRules(accessToken, effectiveMarketCode, { tradeDate: researchDate }),
            fetchMarketSessions(accessToken, effectiveMarketCode),
          ]).then(([calendarRows, rules, sessions]) => {
            setMarketDetails({ calendarRows, rules, sessions });
          })
        : workspace === "data-context"
          ? fetchResearchDataContext(accessToken, { symbol: effectiveSymbol || null }).then(setDataContext)
          : workspace === "instrument-pool" && effectiveMarketCode && effectiveSymbol
            ? fetchInstrumentProfile(accessToken, effectiveMarketCode, effectiveSymbol).then(setSelectedProfile)
            : workspace === "event-radar" && effectiveMarketCode && effectiveSymbol
              ? fetchNewsArticles(accessToken, {
                  market: effectiveMarketCode,
                  symbol: effectiveSymbol,
                  limit: 5,
                }).then((articles) => {
                  setSelectedNewsArticles(articles);
                  setEventSearchApplied(false);
                })
              : Promise.resolve();
    void request
      .then(() => {
        if (mounted) setDetailState({ status: "ready" });
      })
      .catch((error: unknown) => {
        if (mounted) {
          setDetailState({
            status: "error",
            error: error instanceof Error ? error.message : "研究明细加载失败。",
          });
        }
      });
    return () => {
      mounted = false;
    };
  }, [
    accessToken,
    effectiveMarketCode,
    effectiveSymbol,
    researchDate,
    researchMonth,
    state.status,
    workspace,
  ]);

  async function handleEventSearch(query: string) {
    if (!accessToken) return;
    setEventSearchPending(true);
    try {
      setSelectedNewsArticles(
        await fetchNewsArticles(accessToken, {
          market: effectiveMarketCode,
          symbol: effectiveSymbol,
          limit: 20,
          ...(query ? { q: query } : {}),
        }),
      );
      setEventSearchApplied(true);
    } finally {
      setEventSearchPending(false);
    }
  }

  function handleSelectInstrument(marketCode: string, symbol: string) {
    setSelectedMarketCode(marketCode);
    setSelectedSymbol(symbol);
    setSymbolInput(symbol);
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

  const contextControls = (
    <ResearchContextBar
      markets={markets}
      onLocateSecurity={() => setSelectedSymbol(symbolInput.trim())}
      onMarketChange={setSelectedMarketCode}
      onSymbolInputChange={setSymbolInput}
      selectedMarketCode={effectiveMarketCode}
      symbolInput={symbolInput}
    />
  );
  const workspaceDefinition = getWorkflowWorkspaceDefinition("research", workspace);

  return (
    <PageStack>
      {showIntro ? (
        <PageIntroCard
          actionItems={[
            { href: "/quant/projects", label: "查看量化项目" },
            { href: "/research/watchlists", label: "管理观察清单" },
            { href: "/quant/experiments", label: "运行量化实验" },
          ]}
          actionsLabel="研究快捷入口"
          description={workflowDefinitions.research.description}
          title={workflowDefinitions.research.title}
        />
      ) : null}
      {state.status === "loading" ? <LoadingState>正在加载研究数据...</LoadingState> : null}
      {state.status === "error" ? (
        <Alert variant="destructive">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}
      {detailState.status === "error" ? (
        <Alert variant="destructive">
          <AlertDescription>{detailState.error}</AlertDescription>
        </Alert>
      ) : null}

      {workspace === "overview" ? (
        <ResearchWorkspaceFrame
          badge={<StatusPill tone="ok">WealthQuant 已剥离</StatusPill>}
          description={workspaceDefinition.description}
          title={workspaceDefinition.label}
        >
          {contextControls}
          <ResearchOverviewPanel
            articles={newsArticles}
            instruments={instruments.items}
            markets={markets}
            watchlists={watchlists}
          />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "market-rules" ? (
        <ResearchWorkspaceFrame
          badge={<StatusPill tone={marketDetails.rules.length ? "ok" : "neutral"}>{marketDetails.rules.length} 条规则</StatusPill>}
          description={workspaceDefinition.description}
          title={workspaceDefinition.label}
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
          badge={<StatusPill tone={dataContext ? "ok" : "neutral"}>正式数据证据</StatusPill>}
          description={workspaceDefinition.description}
          title={workspaceDefinition.label}
        >
          {contextControls}
          <ResearchDataContextPanel context={dataContext} />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "instrument-pool" ? (
        <ResearchWorkspaceFrame
          badge={<StatusPill tone={freshnessTone(selectedProfile?.data_freshness.status)}>{freshnessText(selectedProfile?.data_freshness ?? null)}</StatusPill>}
          description={workspaceDefinition.description}
          title={workspaceDefinition.label}
        >
          {contextControls}
          <ResearchSecurityPanel
            instruments={instruments.items}
            onSelectInstrument={handleSelectInstrument}
            profile={selectedProfile}
            watchlists={watchlists}
          />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "event-radar" ? (
        <ResearchWorkspaceFrame
          badge={<StatusPill tone={newsArticles.length ? "degraded" : "neutral"}>{newsArticles.length} 条事件</StatusPill>}
          description={workspaceDefinition.description}
          title={workspaceDefinition.label}
        >
          {contextControls}
          <ResearchEventPanel
            articles={eventSearchApplied ? selectedNewsArticles : selectedNewsArticles.length ? selectedNewsArticles : newsArticles}
            onSearch={handleEventSearch}
            searching={eventSearchPending}
          />
        </ResearchWorkspaceFrame>
      ) : null}

      {workspace === "signal-desk" || workspace === "strategy-validation" ? (
        <ResearchWorkspaceFrame
          badge={<StatusPill tone="ok">WealthQuant 权威</StatusPill>}
          description={workspaceDefinition.description}
          title={workspaceDefinition.label}
        >
          <ResearchStrategyPanel />
        </ResearchWorkspaceFrame>
      ) : null}
    </PageStack>
  );
}
