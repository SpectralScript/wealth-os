"use client";

import { WorkspaceGroup } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { ArrowLeft, ChevronRight, Newspaper, Database, Landmark, Maximize2 } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FactGrid } from "@/components/ui/fact-grid";
import { marketPublicationDate } from "./instrument-event-date";
import { InlineGroup } from "@/components/layout/inline-group";
import { DataRecoveryActionGroup } from "@/components/layout/data-recovery-actions";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { WorkspaceInfoTile, WorkspaceStatusTile } from "@/components/layout/workspace-panel";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardHeading } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import { StatusPill } from "@/components/ui/status-pill";
import { TableCell, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { fetchInstrumentLifecycleEvents, processInstrumentLifecycleEvents } from "@/lib/api/corporate-actions";
import { ApiClientError } from "@/lib/api/core";
import { fetchInstrument, fetchInstrumentProfile } from "@/lib/api/market";
import { fetchNewsArticles } from "@/lib/api/research";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import type { InstrumentLifecycleEventApplicationRead } from "@/types/corporate-action";
import type { DailyBarRead } from "@/types/market";
import type {
  CorporateActionRead,
  InstrumentDataFreshnessRead,
  InstrumentIdentifierRead,
  InstrumentRead,
} from "@/types/market";
import type { NewsArticleRead } from "@/types/news";

import { InlineInstrumentMarket, useInstrumentMarketDialog } from "./instrument-market-dialog";
import { InstrumentResearchIdentity } from "./instrument-research-identity";
import { MarketStockGroupActions } from "./market-add-to-stock-group";
import { formatMarketMoney, formatMarketPrice, formatMarketVolume, newsEventTypeText } from "./market-format";
import type { MarketInstrumentTarget } from "./instrument-market-panels";
import { securityRegimeHref } from "./market-mechanisms";
import { isMarketIndexSymbol } from "./market-monitor-client";
import { useSecurityDirectory } from "./stock-label";
import { SymbolChangeDialog } from "./symbol-change-dialog";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready" | "partial"; error?: undefined }
  | { status: "error"; error: string; missing?: boolean };

type InstrumentDetailProps = {
  embedded?: boolean;
  accessToken: string | null;
  isAdmin?: boolean;
  marketCode: string;
  onSymbolApplied?: (newSymbol: string) => void;
  symbol: string;
};
import { beijingStockMessage, stockBoardLabel, stockListingLabel } from "./stock-listing";

const fieldLabels = {
  instrument_type: "证券类型",
  lot_size: "每手股数",
  tick_size: "最小报价单位",
  listing_status: "上市状态",
};

function instrumentTypeText(type: string) {
  const labels: Record<string, string> = {
    bond: "债券",
    etf: "ETF",
    fund: "基金",
    index: "指数",
    depositary_receipt: "存托凭证",
    other: "类型待核实",
    stock: "股票",
  };
  return labels[type] ?? labels[type.toLowerCase()] ?? type;
}

function listingStatusText(status: string) {
  const labels: Record<string, string> = {
    delisted: "已退市",
    listed: "上市",
    pending: "已过会/待上市",
    paused: "暂停上市",
    suspended: "停牌",
  };
  return labels[status] ?? labels[status.toLowerCase()] ?? status;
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

function identifierTypeText(identifierType: string) {
  const labels: Record<string, string> = {
    ticker: "交易代码",
    provider_symbol: "数据源代码",
    isin: "ISIN",
    cusip: "CUSIP",
    sedol: "SEDOL",
    figi: "FIGI",
  };
  return labels[identifierType] ?? identifierType.toUpperCase();
}

function corporateActionTypeText(actionType: string) {
  const labels: Record<string, string> = {
    cash_dividend: "现金分红",
    stock_dividend: "送股",
    split: "拆股",
    reverse_split: "并股",
    rights_issue: "配股",
    symbol_change: "代码变更",
    delisting: "退市",
  };
  return labels[actionType] ?? actionType;
}

function corporateActionStatusText(status: string) {
  const labels: Record<string, string> = {
    announced: "已公告",
    confirmed: "已确认",
    cancelled: "已取消",
    completed: "已实施",
  };
  return labels[status] ?? status;
}

function corporateActionTermsText(terms: Record<string, unknown>) {
  const labels: Record<string, string> = {
    cash_per_share: "每股现金分红",
    new_symbol: "新代码",
    old_symbol: "原代码",
  };
  const entries = Object.entries(terms);
  if (entries.length === 0) {
    return "暂无条款";
  }
  return entries
    .map(
      ([key, value]) =>
        `${labels[key] ?? key}：${typeof value === "object" ? JSON.stringify(value) : String(value)}`,
    )
    .join("；");
}

function lifecycleStatusText(status: string) {
  const labels: Record<string, string> = {
    applied: "已应用",
    blocked: "已阻断",
    scheduled: "已排程",
  };
  return labels[status] ?? status;
}

function lifecycleStatusTone(status: string) {
  if (status === "applied") {
    return "ok";
  }
  if (status === "blocked") {
    return "failed";
  }
  return "neutral";
}

function errorSummary(message: string) {
  return message.trim().replace(/[。.!！?？]+$/, "");
}

type InstrumentLifecyclePanelProps = {
  accessToken: string;
  events: InstrumentLifecycleEventApplicationRead[];
  instrument: InstrumentRead;
  lifecycleError: string | null;
  onReload: () => void;
  onSymbolApplied?: (newSymbol: string) => void;
};

function InstrumentLifecyclePanel({
  accessToken,
  events,
  instrument,
  lifecycleError,
  onReload,
  onSymbolApplied,
}: InstrumentLifecyclePanelProps) {
  const { notify } = useNotifications();
  const [processing, setProcessing] = useState(false);

  async function retryLifecycleEvents() {
    setProcessing(true);
    try {
      const rows = await processInstrumentLifecycleEvents(accessToken, todayChinaIsoDate());
      const current = rows.find((row) => row.instrument_id === instrument.id);
      if (current?.status === "applied") {
        const newSymbol = current.corporate_action.terms.new_symbol;
        notify({
          message: "证券代码变更已应用，正在打开新代码对应的同一永久证券。",
          variant: "success",
        });
        if (typeof newSymbol === "string") {
          onSymbolApplied?.(newSymbol);
          return;
        }
      }
      notify({
        message:
          current?.status === "blocked"
            ? (current.last_error ?? "身份事件仍被活动订单或数据冲突阻断。")
            : "到期证券身份事件已完成重试。",
        variant: current?.status === "blocked" ? "info" : "success",
      });
      onReload();
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "证券身份事件重试失败。",
        variant: "error",
      });
    } finally {
      setProcessing(false);
    }
  }

  return (
    <ContentLayout spacing="compact">
      <InlineGroup justify="between" spacing="default">
        <div>
          <h3 className="text-sm font-semibold text-foreground">身份生命周期事件</h3>
          <p className="mt-1 text-sm text-muted-foreground">查看权威代码变更的排程、阻断与应用证据。</p>
        </div>
        {events.some((event) => event.status === "blocked") ? (
          <Button disabled={processing} onClick={() => void retryLifecycleEvents()} size="sm" variant="outline">
            {processing ? "正在重试..." : "重试到期事件"}
          </Button>
        ) : null}
      </InlineGroup>
      {lifecycleError ? (
        <EmptyState title="身份事件加载失败">
          {errorSummary(lifecycleError)}。主档仍可查看，但请先恢复身份事件接口再登记或重试。
        </EmptyState>
      ) : events.length > 0 ? (
        <DataTable
          aria-label="代码变更与处置"
          rows={events}
          pageSize={15}
          headerClassName="bg-muted/45"
          columns={[
            { label: "状态", value: (r) => lifecycleStatusText(r.status) },
            { label: "代码变化", value: (r) => String(r.corporate_action.terms.old_symbol ?? "") },
            { label: "生效日", value: (r) => r.effective_date },
            { label: "尝试与处置", value: (r) => r.attempt_count },
          ]}
        >
          {(shown) =>
            shown.map((event) => (
              <TableRow key={event.id}>
                <TableCell>
                  <StatusPill tone={lifecycleStatusTone(event.status)}>
                    {lifecycleStatusText(event.status)}
                  </StatusPill>
                </TableCell>
                <TableCell className="font-mono">
                  {String(event.corporate_action.terms.old_symbol ?? "-")} →{" "}
                  {String(event.corporate_action.terms.new_symbol ?? "-")}
                </TableCell>
                <TableCell>{event.effective_date}</TableCell>
                <TableCell className="max-w-md whitespace-normal">
                  <p>{event.attempt_count} 次尝试</p>
                  <p className="mt-1 text-xs leading-5 text-muted-foreground">
                    {event.last_error ??
                      (event.applied_at
                        ? `应用于 ${formatChinaDateTime(event.applied_at)}`
                        : "等待系统按生效日处理")}
                  </p>
                </TableCell>
              </TableRow>
            ))
          }
        </DataTable>
      ) : (
        <EmptyState title="暂无身份生命周期事件">当前证券没有已登记的权威代码变更。</EmptyState>
      )}
    </ContentLayout>
  );
}

export function InstrumentDetail({
  embedded = false,
  accessToken,
  isAdmin = false,
  marketCode,
  onSymbolApplied,
  symbol,
}: InstrumentDetailProps) {
  const marketDialog = useInstrumentMarketDialog();
  const directory = useSecurityDirectory();
  const [instrument, setInstrument] = useState<InstrumentRead | null>(null);
  const [dailyBars, setDailyBars] = useState<DailyBarRead[]>([]);
  const [dataFreshness, setDataFreshness] = useState<InstrumentDataFreshnessRead | null>(null);
  const [identifiers, setIdentifiers] = useState<InstrumentIdentifierRead[]>([]);
  const [corporateActions, setCorporateActions] = useState<CorporateActionRead[]>([]);
  const [lifecycleEvents, setLifecycleEvents] = useState<InstrumentLifecycleEventApplicationRead[]>([]);
  const [lifecycleError, setLifecycleError] = useState<string | null>(null);
  const [newsArticles, setNewsArticles] = useState<NewsArticleRead[] | null | undefined>(undefined);
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [reloadVersion, setReloadVersion] = useState(0);
  const review = useRef<HTMLDivElement>(null);
  const [panel, setPanel] = useState("events");
  const [match, setMatch] = useState<{ day: string; label: string } | null>(null);
  const available = state.status === "ready" || state.status === "partial";
  const needsReview = dataFreshness?.status !== "fresh" || dataFreshness.open_quality_issue_count > 0;
  const orderedNews = newsArticles
    ?.slice()
    .sort((a, b) => Date.parse(b.published_at) - Date.parse(a.published_at));

  const newsByDay = new Map<string, NewsArticleRead[]>();
  for (const article of orderedNews ?? []) {
    const day = marketPublicationDate(article.published_at, instrument?.market.timezone ?? "");
    if (day) newsByDay.set(day, [...(newsByDay.get(day) ?? []), article]);
  }
  const actionsByDay = new Map<string, CorporateActionRead[]>();
  for (const action of corporateActions) {
    const group = actionsByDay.get(action.ex_date) ?? [];
    group.push(action);
    actionsByDay.set(action.ex_date, group);
  }
  const eventDay = panel === "events" ? match?.day : undefined;
  const visibleNews = eventDay ? newsByDay.get(eventDay) : orderedNews;
  const visibleActions = eventDay ? (actionsByDay.get(eventDay) ?? []) : corporateActions;

  function dayContext(day: string) {
    const articles = newsByDay.get(day);
    const actions = actionsByDay.get(day) ?? [];
    if (!articles?.length && !actions.length) return null;
    const label = articles?.[0]?.title ?? corporateActionTypeText(actions[0].action_type);
    return (
      <Button
        type="button"
        variant="secondary"
        size="sm"
        className="h-7 min-w-0 max-w-full px-2 text-xs text-primary"
        onClick={() => visit("events", { day, label })}
      >
        <Newspaper aria-hidden />
        同日事件 {(articles?.length ?? 0) + actions.length}
        <span className="max-w-48 truncate">{label}</span>
      </Button>
    );
  }

  function selectPanel(next: string) {
    setPanel(next);
    setMatch(null);
  }

  function visit(next: string, event?: { day: string; label: string }) {
    setPanel(next);
    setMatch(event ?? null);
    requestAnimationFrame(() => {
      review.current
        ?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')
        ?.focus({ preventScroll: true });
      review.current?.scrollIntoView({ block: "start" });
    });
  }

  useEffect(() => {
    if (embedded || !available) return;
    function restore() {
      const id = window.location.hash.slice(1);
      const section =
        id === "instrument-identity"
          ? "identity"
          : id === "corporate-actions"
            ? "events"
            : id === "instrument-data-freshness"
              ? "data"
              : null;
      if (!section) return;
      setPanel(section);
      setMatch(null);
      requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ block: "start" }));
    }
    restore();
    window.addEventListener("hashchange", restore);
    return () => window.removeEventListener("hashchange", restore);
  }, [available, embedded]);

  function compareDay(day: string | null, label: string) {
    if (state.status === "partial")
      return <span className="text-xs text-muted-foreground">档案日 K 暂不可用</span>;
    if (!day || !dailyBars.some((bar) => bar.trade_date === day)) {
      return <span className="text-xs text-muted-foreground">{day ? "档案无当日日 K" : "发布日期待核对"}</span>;
    }
    return (
      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={() => visit("data", { day, label })}
      >
        核对 {day} 日 K
      </Button>
    );
  }

  const exchange = instrument?.exchange.code.toUpperCase();
  const suffix = exchange === "SSE" ? "SH" : exchange === "SZSE" ? "SZ" : exchange === "BSE" ? "BJ" : null;
  const instrumentType = instrument?.research_object?.kind ?? instrument?.instrument_type.toLowerCase();
  const hasTradingUnits = instrument?.research_object
    ? instrument.research_object.trading_access === "direct"
    : instrumentType === "stock" || instrumentType === "etf";
  const marketKind =
    instrumentType === "etf" || instrumentType === "fund"
      ? "fund"
      : instrumentType === "index" || instrumentType === "stock"
        ? instrumentType
        : null;
  const rawSymbol = instrument?.symbol.trim().toUpperCase().replace(/\.SS$/, ".SH") ?? "";
  const marketSymbol = suffix && /^\d{6}$/.test(rawSymbol) ? `${rawSymbol}.${suffix}` : rawSymbol;
  const listingBoard = stockBoardLabel(instrument?.listing_board);
  const canOpenMarket =
    marketKind === "index"
      ? isMarketIndexSymbol(marketSymbol)
      : Boolean(suffix) && /^\d{6}\.(SH|SZ|BJ)$/.test(marketSymbol) && marketSymbol.endsWith(`.${suffix}`);

  // 只有档案确实不存在时才使用受管目录，权限和服务错误仍按原流程反馈。
  const catalogTarget =
    state.status === "error" && state.missing ? directory.resolve(symbol, marketCode).target : undefined;
  const marketTarget: MarketInstrumentTarget | undefined =
    instrument && marketKind && canOpenMarket
      ? {
          kind: marketKind,
          symbol: marketSymbol,
          name: instrument.name,
          listing_board: instrument.listing_board,
        }
      : catalogTarget;

  useEffect(() => {
    let mounted = true;

    async function loadInstrument() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      setMatch(null);
      try {
        const profile = await fetchInstrumentProfile(accessToken, marketCode, symbol).catch(
          async (error: unknown) => {
            if (!(error instanceof ApiClientError) || error.status < 500) throw error;
            return { instrument: await fetchInstrument(accessToken, marketCode, symbol) };
          },
        );
        if (mounted) {
          setInstrument(profile.instrument);
          if ("daily_bars" in profile) {
            setDailyBars(profile.daily_bars);
            setDataFreshness(profile.data_freshness);
            setIdentifiers(profile.identifiers ?? []);
            setCorporateActions(profile.corporate_actions ?? []);
            setState({ status: "ready" });
          } else {
            setDailyBars([]);
            setDataFreshness(null);
            setIdentifiers([]);
            setCorporateActions([]);
            setState({ status: "partial" });
          }
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            missing: error instanceof ApiClientError && error.status === 404,
            error: error instanceof Error ? error.message : "标的详情加载失败。",
          });
        }
      }
    }

    if (accessToken) {
      setNewsArticles(undefined);
      void fetchNewsArticles(accessToken, { market: marketCode, symbol, limit: 5 })
        .then((articles) => {
          if (mounted) setNewsArticles(articles);
        })
        .catch(() => {
          if (mounted) setNewsArticles(null);
        });
    }
    void loadInstrument();

    return () => {
      mounted = false;
    };
  }, [accessToken, marketCode, reloadVersion, symbol]);

  useEffect(() => {
    let mounted = true;
    if (!accessToken || !isAdmin || !instrument?.id) {
      setLifecycleEvents([]);
      setLifecycleError(null);
      return;
    }
    void fetchInstrumentLifecycleEvents(accessToken, { limit: 500 })
      .then((rows) => {
        if (mounted) {
          setLifecycleEvents(rows.filter((row) => row.instrument_id === instrument.id));
          setLifecycleError(null);
        }
      })
      .catch((error: unknown) => {
        if (mounted) {
          setLifecycleError(error instanceof Error ? error.message : "证券身份事件加载失败。");
        }
      });
    return () => {
      mounted = false;
    };
  }, [accessToken, instrument?.id, isAdmin, reloadVersion]);

  const actions = (
    <>
      {marketDialog && instrument && marketTarget?.kind === "stock" ? (
        <MarketStockGroupActions key={marketSymbol} symbol={marketSymbol} name={instrument.name} />
      ) : null}
      {!embedded && marketDialog && marketTarget ? (
        <Button
          variant="outline"
          size="sm"
          className="max-sm:size-9 max-sm:p-0"
          title="弹出行情"
          aria-label="弹出行情"
          onClick={() => marketDialog.open(marketTarget)}
        >
          <Maximize2 aria-hidden className="sm:hidden" />
          <span className="hidden sm:inline">弹出行情</span>
        </Button>
      ) : null}
      {marketTarget && (marketTarget.kind === "stock" || marketTarget.kind === "fund") ? (
        <Button asChild variant="outline" size="sm">
          <Link href={securityRegimeHref(marketTarget.symbol, marketTarget.kind)}>查看局部状态</Link>
        </Button>
      ) : null}
      {marketDialog && instrument && marketKind === "index" && canOpenMarket ? (
        <Button
          variant="outline"
          size="sm"
          onClick={() =>
            marketDialog.open(
              {
                kind: "index",
                symbol: marketSymbol,
                name: instrument.name,
              },
              "constituents",
            )
          }
        >
          查看成分
        </Button>
      ) : null}
      {!embedded && (
        <Button asChild size="sm" variant="ghost" className="max-sm:size-9 max-sm:p-0">
          <Link href="/research/projects" aria-label="返回研究项目" title="返回研究项目">
            <ArrowLeft aria-hidden />
            <span className="hidden sm:inline">返回研究项目</span>
          </Link>
        </Button>
      )}
    </>
  );
  return (
    <WorkspacePage
      title={instrument?.name ?? catalogTarget?.name ?? "标的详情"}
      description={
        marketKind === "stock" && instrument
          ? [
              marketTarget?.symbol ?? instrument.symbol,
              stockListingLabel(marketSymbol, instrument.listing_board) || instrument.exchange.name,
            ].join(" · ")
          : `${instrument?.market.code ?? marketCode} / ${instrument?.symbol ?? symbol}`
      }
      embedded={embedded}
      actions={actions}
      navigation={embedded && marketTarget ? <InlineGroup justify="end">{actions}</InlineGroup> : null}
    >
      {catalogTarget ? (
        <Alert>
          <AlertDescription>暂无本地证券档案，以下展示受管目录中该标的的行情与资料。</AlertDescription>
        </Alert>
      ) : state.status === "loading" || state.status === "error" ? (
        <Card>
          <CardContent className="p-5 sm:p-6">
            {state.status === "loading" ? <LoadingState>正在加载标的详情...</LoadingState> : null}

            {state.status === "error" && state.error === beijingStockMessage ? (
              <EmptyState title={beijingStockMessage} />
            ) : state.status === "error" ? (
              <EmptyState
                actionItems={[
                  marketCode.toUpperCase() === "CN"
                    ? { href: "/data/assets?item=cn_a_instruments", label: "查看证券主数据" }
                    : { href: "/data/assets", label: "查看标准数据" },
                ]}
                actionsLabel="标的详情恢复路径"
                title="无法加载标的详情"
              >
                {errorSummary(state.error)}。请核对市场和证券代码，或检查标准数据中的证券主数据。
              </EmptyState>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
      {state.status === "partial" ? (
        <Alert>
          <AlertTitle>已显示证券基本档案</AlertTitle>
          <AlertDescription className="flex flex-wrap items-center gap-3">
            <span>档案日 K、代码历史和公司行动暂时无法读取。</span>
            <Button
              size="sm"
              type="button"
              variant="outline"
              onClick={() => setReloadVersion((version) => version + 1)}
            >
              重新读取资料
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      {available && instrument ? (
        <Card density="compact" className="grid overflow-hidden" asChild>
          <nav
            aria-label="标的研究线索"
            className="grid min-w-0 divide-y sm:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)_minmax(0,1fr)] sm:divide-x sm:divide-y-0"
          >
            {[
              {
                key: "events",
                icon: Newspaper,
                label: "最近公告与新闻",
                text:
                  newsArticles === undefined
                    ? "读取中…"
                    : newsArticles === null
                      ? "读取失败，检查来源"
                      : (orderedNews?.[0]?.title ??
                        (corporateActions.length ? `查看 ${corporateActions.length} 项公司行动` : "暂无关联报道")),
              },
              {
                key: "data",
                icon: Database,
                label: "档案日 K",
                text: dataFreshness
                  ? `${dataFreshness.latest_trade_date ?? "无日期"} · ${freshnessStatusText(dataFreshness.status)}${dataFreshness.open_quality_issue_count ? " · " + dataFreshness.open_quality_issue_count + " 项待核对" : ""}`
                  : "覆盖待核对",
              },
              {
                key: "identity",
                icon: Landmark,
                label: "证券档案",
                text: [instrument.exchange.name, listingStatusText(instrument.listing_status)].join(" · "),
              },
            ].map(({ key, label, icon: Icon, text }) => (
              <Button
                key={key}
                type="button"
                variant="ghost"
                onClick={() => visit(key)}
                className="h-auto min-h-11 min-w-0 justify-start gap-2 rounded-none px-3 py-2 text-left sm:gap-3 sm:px-4 sm:py-3"
              >
                <Icon aria-hidden className="shrink-0 text-primary" />
                <span className="flex min-w-0 flex-1 items-baseline gap-2 sm:grid sm:gap-1">
                  <span className="shrink-0 text-xs font-normal text-muted-foreground">{label}</span>
                  <span
                    title={text}
                    className={key === "data" && needsReview ? "truncate text-warning" : "truncate"}
                  >
                    {text}
                  </span>
                </span>
                <ChevronRight aria-hidden className="shrink-0 text-muted-foreground" />
              </Button>
            ))}
          </nav>
        </Card>
      ) : null}
      {marketTarget && (available || catalogTarget) ? (
        <Card asChild variant="flat">
          <section aria-label="标的行情与走势">
            <InlineInstrumentMarket
              key={marketTarget.symbol}
              target={marketTarget}
              dayContext={dayContext}
              showIdentity={Boolean(catalogTarget)}
            />
          </section>
        </Card>
      ) : null}
      {available && instrument ? (
        <Tabs value={panel} onValueChange={selectPanel} ref={review} className="min-w-0 scroll-mt-24">
          <TabsList aria-label="标的研究明细">
            <TabsTrigger value="events">事件复盘</TabsTrigger>
            <TabsTrigger value="data">行情核验</TabsTrigger>
            <TabsTrigger value="identity">证券档案</TabsTrigger>
          </TabsList>
          <TabsContent value="events">
            <WorkspaceGroup aria-label="报道与公司行动">
              {eventDay && (
                <InlineGroup justify="between">
                  <strong className="text-sm">{eventDay} · 已载入的同日事件</strong>
                  <Button type="button" size="sm" variant="outline" onClick={() => setMatch(null)}>
                    显示全部事件
                  </Button>
                </InlineGroup>
              )}
              {!eventDay || visibleNews?.length ? (
                <Card>
                  <CardHeader layout="toolbar">
                    <div className="min-w-0 flex-1 basis-52">
                      <h2 className="text-base font-semibold text-foreground">关联新闻公告</h2>
                      <CardDescription>最近 5 条按市场当地日期关联。盘后公告不计入当日盘中信息。</CardDescription>
                    </div>
                    {newsArticles ? (
                      <span className="text-sm text-muted-foreground">{visibleNews?.length} 条</span>
                    ) : null}
                  </CardHeader>

                  <CardContent>
                    {newsArticles === undefined ? (
                      <LoadingState>正在读取关联新闻公告</LoadingState>
                    ) : !newsArticles?.length ? (
                      <EmptyState
                        title={newsArticles ? "暂无关联新闻公告" : "暂时无法读取新闻公告"}
                        action={
                          <EmptyActionGroup label="标的新闻公告恢复路径">
                            <Button asChild size="sm">
                              <Link href="/research/events">查看研究事件</Link>
                            </Button>
                            <Button asChild size="sm" variant="outline">
                              <Link href="/data/sources">检查公告来源</Link>
                            </Button>
                          </EmptyActionGroup>
                        }
                      >
                        可检查公告来源，或到研究项目查看人工登记的事件。
                      </EmptyState>
                    ) : (
                      <ContentLayout spacing="compact">
                        {visibleNews?.map((article) => (
                          <article
                            key={article.id}
                            className="min-w-0 border-b pb-4 last:border-0 last:pb-0 [overflow-wrap:anywhere]"
                          >
                            <InlineGroup align="start" justify="between" spacing="default">
                              <div>
                                <h3 className="font-medium text-foreground">{article.title}</h3>
                                {article.summary ? (
                                  <p className="mt-2 text-sm leading-6 text-muted-foreground">{article.summary}</p>
                                ) : null}
                              </div>
                              <Badge variant="outline">重要性 {article.importance}</Badge>
                            </InlineGroup>
                            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
                              <span>
                                {marketPublicationDate(article.published_at, "Asia/Shanghai")
                                  ? "发布于 " + formatChinaDateTime(article.published_at) + "（北京时间）"
                                  : "发布时间待核对"}
                              </span>
                              {compareDay(
                                marketPublicationDate(article.published_at, instrument.market.timezone),
                                article.title,
                              )}
                              <Badge variant="secondary">{article.source.code}</Badge>
                              <Badge variant="secondary">{newsEventTypeText(article.event_type)}</Badge>
                              {(article.source_document.document_url ?? article.canonical_url) ? (
                                <Button asChild size="sm" variant="outline">
                                  <a
                                    href={
                                      article.source_document.document_url ?? article.canonical_url ?? undefined
                                    }
                                    rel="noreferrer noopener"
                                    target="_blank"
                                  >
                                    查看原文
                                  </a>
                                </Button>
                              ) : null}
                            </div>
                          </article>
                        ))}
                      </ContentLayout>
                    )}
                  </CardContent>
                </Card>
              ) : null}

              {state.status === "ready" && (!eventDay || visibleActions.length > 0) ? (
                <Card id="corporate-actions" className="scroll-mt-24">
                  <CardHeader layout="toolbar">
                    <div className="min-w-0 flex-1 basis-52">
                      <h2 className="text-base font-semibold text-foreground">公司行动</h2>
                      <CardDescription className="mt-2">
                        按除权或生效日核对，展示当前已知的最新修订。
                      </CardDescription>
                    </div>
                    <Badge variant="secondary">{visibleActions.length} 项</Badge>
                  </CardHeader>
                  <CardContent>
                    {visibleActions.length > 0 ? (
                      <DataTable
                        aria-label="公司行动"
                        rows={visibleActions}
                        pageSize={15}
                        headerClassName="bg-muted/45"
                        columns={[
                          { label: "公司行动", value: (r) => corporateActionTypeText(r.action_type) },
                          { label: "除权/生效日", value: (r) => r.ex_date },
                          { label: "条款", value: (r) => corporateActionTermsText(r.terms) },
                          { label: "已知时间与来源", value: (r) => r.known_at },
                        ]}
                      >
                        {(shown) =>
                          shown.map((action) => (
                            <TableRow key={action.id}>
                              <TableCell>
                                <InlineGroup>
                                  <span className="font-medium text-foreground">
                                    {corporateActionTypeText(action.action_type)}
                                  </span>
                                  <Badge variant="outline">{corporateActionStatusText(action.status)}</Badge>
                                </InlineGroup>
                              </TableCell>
                              <TableCell>
                                <div className="grid justify-items-start">
                                  {action.ex_date}
                                  {compareDay(
                                    action.ex_date,
                                    corporateActionTypeText(action.action_type) + " · 除权/生效日",
                                  )}
                                </div>
                              </TableCell>
                              <TableCell className="max-w-md whitespace-normal leading-6">
                                {corporateActionTermsText(action.terms)}
                              </TableCell>
                              <TableCell>
                                <p>{formatChinaDateTime(action.known_at)}</p>
                                <p className="mt-1 text-xs text-muted-foreground">
                                  {action.provider_code} · {action.source_event_id}
                                </p>
                              </TableCell>
                            </TableRow>
                          ))
                        }
                      </DataTable>
                    ) : (
                      <EmptyState
                        title="暂无公司行动"
                        action={
                          <Button asChild size="sm" variant="outline">
                            <Link href="/data/sources">检查数据源</Link>
                          </Button>
                        }
                      >
                        这里显示已接入的分红、拆并股、配股、代码变更和退市记录。
                      </EmptyState>
                    )}
                  </CardContent>
                </Card>
              ) : null}
            </WorkspaceGroup>
          </TabsContent>
          <TabsContent value="data">
            <WorkspaceGroup aria-label="行情质量与日线">
              {match && (
                <Alert>
                  <AlertTitle>{match.label}</AlertTitle>
                  <AlertDescription>
                    <InlineGroup justify="between">
                      <span>仅显示 {match.day} 的档案日 K，不代表事件引起的价格变化。</span>
                      <Button variant="outline" type="button" size="sm" onClick={() => setMatch(null)}>
                        显示全部交易日
                      </Button>
                    </InlineGroup>
                  </AlertDescription>
                </Alert>
              )}
              {dataFreshness ? (
                <Card aria-labelledby="instrument-data-freshness" role="region">
                  <CardHeader layout="toolbar">
                    <div className="min-w-0 flex-1 basis-52">
                      <h2 className="text-base font-semibold text-foreground" id="instrument-data-freshness">
                        行情更新
                      </h2>
                    </div>
                  </CardHeader>

                  <CardContent>
                    <div className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
                      <WorkspaceInfoTile label="最新交易日" value={dataFreshness.latest_trade_date ?? "—"} />
                      <WorkspaceInfoTile
                        label="预期交易日"
                        value={dataFreshness.expected_latest_trade_date ?? "—"}
                      />
                      <WorkspaceInfoTile label="行情来源" value={dataFreshness.latest_provider_code ?? "—"} />
                      <WorkspaceStatusTile
                        detail={`${dataFreshness.open_quality_issue_count} 个开放质量问题`}
                        label="质量问题"
                        status={freshnessStatusText(dataFreshness.status)}
                        tone={freshnessTone(dataFreshness.status)}
                      />
                    </div>

                    {dataFreshness.quality_issue_types.length > 0 ? (
                      <div className="mt-4 flex flex-wrap gap-2 text-sm text-muted-foreground">
                        {dataFreshness.quality_issue_types.map((issueType) => (
                          <Badge key={issueType} variant="secondary">
                            {qualityIssueTypeText(issueType)}
                          </Badge>
                        ))}
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              ) : null}

              <Card>
                <CardHeader layout="toolbar">
                  <div className="min-w-0 flex-1 basis-52">
                    <h2 className="text-base font-semibold text-foreground">最近日 K</h2>
                    <CardDescription>证券档案中的日线记录，价格口径可能与上方复权图不同。</CardDescription>
                  </div>
                  <span className="text-sm text-muted-foreground">
                    {match ? "1 条匹配" : dailyBars.length + " 条记录"}
                  </span>
                </CardHeader>

                <CardContent>
                  {dailyBars.length === 0 ? (
                    <EmptyState
                      title={state.status === "partial" ? "暂时无法读取日 K 数据" : "暂无日 K 数据"}
                      action={
                        <DataRecoveryActionGroup
                          groupLabel="标的日 K 数据恢复路径"
                          primaryHref={
                            marketCode.toUpperCase() === "CN"
                              ? "/data/assets?item=cn_a_daily_bars"
                              : "/data/assets"
                          }
                          primaryLabel="查看行情数据"
                          secondaryHref="/data/sources"
                          secondaryLabel="检查数据源"
                        />
                      }
                    >
                      可在标准数据中核对已准备的行情范围和可用版本。
                    </EmptyState>
                  ) : (
                    <DataTable
                      aria-label="最近日 K"
                      rows={match ? dailyBars.filter((bar) => bar.trade_date === match.day) : dailyBars}
                      pageSize={15}
                      initialSort={{ column: 0, direction: "descending" }}
                      headerClassName="bg-muted/45"
                      columns={[
                        { label: "交易日", value: (r) => r.trade_date },
                        { label: "开盘", numeric: true, value: (r) => Number(r.open) },
                        { label: "最高", numeric: true, value: (r) => Number(r.high) },
                        { label: "最低", numeric: true, value: (r) => Number(r.low) },
                        { label: "收盘", numeric: true, value: (r) => Number(r.close) },
                        { label: "成交量", numeric: true, value: (r) => Number(r.volume) },
                        { label: "成交额", numeric: true, value: (r) => Number(r.amount) },
                      ]}
                    >
                      {(shown) =>
                        shown.map((bar) => (
                          <TableRow key={bar.id}>
                            <TableCell className="font-medium text-foreground">{bar.trade_date}</TableCell>
                            <TableCell numeric>{formatMarketPrice(bar.open)}</TableCell>
                            <TableCell numeric>{formatMarketPrice(bar.high)}</TableCell>
                            <TableCell numeric>{formatMarketPrice(bar.low)}</TableCell>
                            <TableCell numeric className="font-medium text-foreground">
                              {formatMarketPrice(bar.close)}
                            </TableCell>
                            <TableCell numeric>{formatMarketVolume(bar.volume)}</TableCell>
                            <TableCell numeric>{formatMarketMoney(bar.amount)}</TableCell>
                          </TableRow>
                        ))
                      }
                    </DataTable>
                  )}
                </CardContent>
              </Card>
            </WorkspaceGroup>
          </TabsContent>
          <TabsContent value="identity">
            <WorkspaceGroup aria-label="交易规则与证券身份">
              <Card>
                <CardHeading level={2} title="市场与交易规则" />
                <CardContent>
                  <FactGrid
                    columns={4}
                    facts={[
                      {
                        label: fieldLabels.instrument_type,
                        value: instrumentTypeText(instrumentType ?? instrument.instrument_type),
                      },
                      { label: fieldLabels.listing_status, value: listingStatusText(instrument.listing_status) },
                      { label: "市场", value: instrument.market.name },
                      { label: "交易所", value: instrument.exchange.name + " · " + instrument.exchange.code },
                      { label: "币种", value: instrument.market.currency },
                      { label: "时区", value: instrument.market.timezone },
                      ...(marketKind === "stock" && listingBoard
                        ? [{ label: "上市板别", value: listingBoard }]
                        : []),
                      ...(hasTradingUnits
                        ? [
                            { label: fieldLabels.lot_size, value: String(instrument.lot_size) },
                            { label: fieldLabels.tick_size, value: instrument.tick_size },
                          ]
                        : []),
                    ]}
                  />
                </CardContent>
              </Card>
              {instrument?.research_object &&
              accessToken &&
              (state.status === "ready" || state.status === "partial") ? (
                <InstrumentResearchIdentity key={instrument.id} instrument={instrument} token={accessToken} />
              ) : null}

              {state.status === "ready" && instrument ? (
                <Card id="instrument-identity" className="scroll-mt-24">
                  <CardHeader layout="toolbar">
                    <div className="min-w-0 flex-1 basis-52">
                      <h2 className="text-base font-semibold text-foreground">证券身份与代码历史</h2>
                      <CardDescription className="mt-2">
                        证券编号保持不变，可按有效期追溯历史代码。
                      </CardDescription>
                    </div>
                    <InlineGroup align="stretch" justify="end">
                      <Badge variant="secondary">{identifiers.length} 个标识版本</Badge>
                      {isAdmin && accessToken ? (
                        <SymbolChangeDialog
                          accessToken={accessToken}
                          currentSymbol={instrument.symbol}
                          market={instrument.market.code}
                          onCreated={async (application) => {
                            if (application.status === "applied") {
                              const newSymbol = application.corporate_action.terms.new_symbol;
                              if (typeof newSymbol === "string") {
                                onSymbolApplied?.(newSymbol);
                                return;
                              }
                            }
                            setReloadVersion((version) => version + 1);
                          }}
                        />
                      ) : null}
                    </InlineGroup>
                  </CardHeader>
                  <CardContent layout="stack">
                    <div className="grid gap-4 md:grid-cols-3">
                      <WorkspaceInfoTile
                        detail="跨行情、研究、组合和公司行动保持不变"
                        label="永久证券编号"
                        value={instrument.id}
                      />
                      <WorkspaceInfoTile label="上市日期" value={instrument.listed_on ?? "尚未同步"} />
                      <WorkspaceInfoTile label="退市日期" value={instrument.delisted_on ?? "未退市/尚未同步"} />
                    </div>
                    {identifiers.length > 0 ? (
                      <DataTable
                        aria-label="历史标识"
                        rows={identifiers}
                        pageSize={15}
                        headerClassName="bg-muted/45"
                        columns={[
                          { label: "标识", value: (r) => r.value },
                          { label: "来源", value: (r) => r.provider_code },
                          { label: "有效期", value: (r) => r.valid_from },
                          { label: "系统已知", value: (r) => r.known_at },
                        ]}
                      >
                        {(shown) =>
                          shown.map((identifier) => (
                            <TableRow key={identifier.id}>
                              <TableCell>
                                <InlineGroup>
                                  <span className="font-mono font-medium text-foreground">{identifier.value}</span>
                                  <Badge variant="outline">{identifierTypeText(identifier.identifier_type)}</Badge>
                                </InlineGroup>
                              </TableCell>
                              <TableCell>{identifier.provider_code}</TableCell>
                              <TableCell>
                                {identifier.valid_from} 至 {identifier.valid_to ?? "当前"}
                              </TableCell>
                              <TableCell>{formatChinaDateTime(identifier.known_at)}</TableCell>
                            </TableRow>
                          ))
                        }
                      </DataTable>
                    ) : (
                      <EmptyState title="暂无代码历史">
                        当前证券只有主档代码，等待下一次证券主数据同步补充版本化标识。
                      </EmptyState>
                    )}
                    {isAdmin ? (
                      accessToken ? (
                        <InstrumentLifecyclePanel
                          accessToken={accessToken}
                          events={lifecycleEvents}
                          instrument={instrument}
                          lifecycleError={lifecycleError}
                          onReload={() => setReloadVersion((version) => version + 1)}
                          onSymbolApplied={onSymbolApplied}
                        />
                      ) : null
                    ) : null}
                  </CardContent>
                </Card>
              ) : null}
            </WorkspaceGroup>
          </TabsContent>
        </Tabs>
      ) : null}
    </WorkspacePage>
  );
}
