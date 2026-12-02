"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { DataRecoveryActionGroup } from "@/components/layout/data-recovery-actions";
import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { WorkspaceInfoTile, WorkspaceStatusTile } from "@/components/layout/workspace-panel";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import { StatusPill } from "@/components/ui/status-pill";
import { TableCell, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import {
  fetchInstrumentLifecycleEvents,
  processInstrumentLifecycleEvents,
} from "@/lib/api/corporate-actions";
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
import {
  formatMarketMoney,
  formatMarketPrice,
  formatMarketVolume,
  newsEventTypeText,
} from "./market-format";
import type { MarketInstrumentTarget } from "./instrument-market-panels";
import { securityRegimeHref } from "./market-mechanisms";
import { isMarketIndexSymbol } from "./market-monitor-client";
import { SymbolChangeDialog } from "./symbol-change-dialog";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready" | "partial"; error?: undefined }
  | { status: "error"; error: string };

type InstrumentDetailProps = {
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
  const entries = Object.entries(terms);
  if (entries.length === 0) {
    return "暂无条款";
  }
  return entries
    .map(([key, value]) => `${key}：${typeof value === "object" ? JSON.stringify(value) : String(value)}`)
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
      const rows = await processInstrumentLifecycleEvents(
        accessToken,
        todayChinaIsoDate(),
      );
      const current = rows.find(
        (row) => row.instrument_id === instrument.id,
      );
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
            ? current.last_error ?? "身份事件仍被活动订单或数据冲突阻断。"
            : "到期证券身份事件已完成重试。",
        variant: current?.status === "blocked" ? "info" : "success",
      });
      onReload();
    } catch (error: unknown) {
      notify({
        message:
          error instanceof Error ? error.message : "证券身份事件重试失败。",
        variant: "error",
      });
    } finally {
      setProcessing(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-foreground">
            身份生命周期事件
          </h3>
          <p className="mt-1 text-sm text-muted-foreground">
            查看权威代码变更的排程、阻断与应用证据。
          </p>
        </div>
        {events.some((event) => event.status === "blocked") ? (
          <Button
            disabled={processing}
            onClick={() => void retryLifecycleEvents()}
            size="sm"
            variant="outline"
          >
            {processing ? "正在重试..." : "重试到期事件"}
          </Button>
        ) : null}
      </div>
      {lifecycleError ? (
        <EmptyState title="身份事件加载失败">
          {errorSummary(lifecycleError)}。主档仍可查看，但请先恢复身份事件接口再登记或重试。
        </EmptyState>
      ) : events.length > 0 ? (
        <DataTable aria-label="代码变更与处置" rows={events} pageSize={15} headerClassName="bg-muted/45"
          columns={[
            { label: "状态", value: r => lifecycleStatusText(r.status) },
            { label: "代码变化", value: r => String(r.corporate_action.terms.old_symbol ?? "") },
            { label: "生效日", value: r => r.effective_date },
            { label: "尝试与处置", value: r => r.attempt_count },
          ]}>
          {(shown) => shown.map((event) => (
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
              ))}
        </DataTable>
      ) : (
        <EmptyState title="暂无身份生命周期事件">
          当前证券没有已登记的权威代码变更。
        </EmptyState>
      )}
    </div>
  );
}

export function InstrumentDetail({
  accessToken,
  isAdmin = false,
  marketCode,
  onSymbolApplied,
  symbol,
}: InstrumentDetailProps) {
  const marketDialog = useInstrumentMarketDialog();
  const [instrument, setInstrument] = useState<InstrumentRead | null>(null);
  const [dailyBars, setDailyBars] = useState<DailyBarRead[]>([]);
  const [dataFreshness, setDataFreshness] = useState<InstrumentDataFreshnessRead | null>(null);
  const [identifiers, setIdentifiers] = useState<InstrumentIdentifierRead[]>([]);
  const [corporateActions, setCorporateActions] = useState<CorporateActionRead[]>([]);
  const [lifecycleEvents, setLifecycleEvents] = useState<
    InstrumentLifecycleEventApplicationRead[]
  >([]);
  const [lifecycleError, setLifecycleError] = useState<string | null>(null);
  const [newsArticles, setNewsArticles] = useState<NewsArticleRead[] | null | undefined>(undefined);
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [reloadVersion, setReloadVersion] = useState(0);
  const exchange = instrument?.exchange.code.toUpperCase();
  const suffix = exchange === "SSE" ? "SH" : exchange === "SZSE" ? "SZ" : exchange === "BSE" ? "BJ" : null;
  const instrumentType = instrument?.research_object?.kind ?? instrument?.instrument_type.toLowerCase();
  const hasTradingUnits = instrument?.research_object
    ? instrument.research_object.trading_access === "direct"
    : instrumentType === "stock" || instrumentType === "etf";
  const marketKind = instrumentType === "etf" || instrumentType === "fund" ? "fund" :
    instrumentType === "index" || instrumentType === "stock" ? instrumentType : null;
  const rawSymbol = instrument?.symbol.trim().toUpperCase().replace(/\.SS$/, ".SH") ?? "";
  const marketSymbol = suffix && /^\d{6}$/.test(rawSymbol) ? `${rawSymbol}.${suffix}` : rawSymbol;
  const listingBoard = stockBoardLabel(instrument?.listing_board);
  const canOpenMarket = marketKind === "index" ? isMarketIndexSymbol(marketSymbol) :
    Boolean(suffix) && /^\d{6}\.(SH|SZ|BJ)$/.test(marketSymbol) && marketSymbol.endsWith(`.${suffix}`);

  const marketTarget: MarketInstrumentTarget | undefined = instrument && marketKind && canOpenMarket ? {
    kind: marketKind, symbol: marketSymbol, name: instrument.name, listing_board: instrument.listing_board,
  } : undefined;

  useEffect(() => {
    let mounted = true;

    async function loadInstrument() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const profile = await fetchInstrumentProfile(accessToken, marketCode, symbol).catch(async (error: unknown) => {
          if (!(error instanceof ApiClientError) || error.status < 500) throw error;
          return { instrument: await fetchInstrument(accessToken, marketCode, symbol) };
        });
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
            error: error instanceof Error ? error.message : "标的详情加载失败。",
          });
        }
      }
    }

    if (accessToken) {
      setNewsArticles(undefined);
      void fetchNewsArticles(accessToken, { market: marketCode, symbol, limit: 5 })
        .then((articles) => { if (mounted) setNewsArticles(articles); })
        .catch(() => { if (mounted) setNewsArticles(null); });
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
          setLifecycleEvents(
            rows.filter((row) => row.instrument_id === instrument.id),
          );
          setLifecycleError(null);
        }
      })
      .catch((error: unknown) => {
        if (mounted) {
          setLifecycleError(
            error instanceof Error
              ? error.message
              : "证券身份事件加载失败。",
          );
        }
      });
    return () => {
      mounted = false;
    };
  }, [accessToken, instrument?.id, isAdmin, reloadVersion]);

  return (
    <PageStack>
      <PageHeader
        title={instrument?.name ?? "标的详情"}
        description={marketKind === "stock" && instrument
          ? [marketTarget?.symbol ?? instrument.symbol, stockListingLabel(marketSymbol, instrument.listing_board) || instrument.exchange.name].join(" · ")
          : `${instrument?.market.code ?? marketCode} / ${instrument?.symbol ?? symbol}`}
        actions={<>
          {marketDialog && instrument && marketTarget?.kind === "stock" ? (
            <MarketStockGroupActions key={marketSymbol} symbol={marketSymbol} name={instrument.name} />
          ) : null}
          {marketDialog && marketTarget ? (
            <Button variant="outline" size="sm" onClick={() => marketDialog.open(marketTarget)}>弹出行情</Button>
          ) : null}
          {marketTarget && (marketTarget.kind === "stock" || marketTarget.kind === "fund") ? (
            <Button asChild variant="outline" size="sm">
              <Link href={securityRegimeHref(marketTarget.symbol, marketTarget.kind)}>查看局部状态</Link>
            </Button>
          ) : null}
          {marketDialog && instrument && marketKind === "index" && canOpenMarket ? (
            <Button variant="outline" size="sm" onClick={() => marketDialog.open({
              kind: "index", symbol: marketSymbol, name: instrument.name,
            }, "constituents")}>查看成分</Button>
          ) : null}
          <Button asChild size="sm" variant="outline"><Link href="/research/projects">返回研究项目</Link></Button>
        </>}
      />
      {marketTarget && (state.status === "ready" || state.status === "partial") ? (
        <Card asChild variant="flat"><section aria-label="标的行情与走势">
          <InlineInstrumentMarket key={marketTarget.symbol} target={marketTarget} showIdentity={false} />
        </section></Card>
      ) : null}
      <Card>
        <CardContent className="p-5 sm:p-6">
          {state.status === "loading" ? (
            <LoadingState>正在加载标的详情...</LoadingState>
          ) : null}

          {state.status === "error" && state.error === beijingStockMessage ? <EmptyState title={beijingStockMessage} />
            : state.status === "error" ? (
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

          {(state.status === "ready" || state.status === "partial") && instrument ? (
            <>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <WorkspaceInfoTile
                  label={fieldLabels.instrument_type}
                  value={instrumentTypeText(instrumentType ?? instrument.instrument_type)}
                />
                {hasTradingUnits ? <><WorkspaceInfoTile
                  label={fieldLabels.lot_size}
                  value={String(instrument.lot_size)}
                />
                <WorkspaceInfoTile label={fieldLabels.tick_size} value={instrument.tick_size} /></> : null}
                <WorkspaceInfoTile
                  label={fieldLabels.listing_status}
                  value={listingStatusText(instrument.listing_status)}
                />
              </div>
            </>
          ) : null}
        </CardContent>
      </Card>

      {instrument?.research_object && accessToken && (state.status === "ready" || state.status === "partial")
        ? <InstrumentResearchIdentity key={instrument.id} instrument={instrument} token={accessToken} />
        : null}

      {state.status === "partial" ? (
        <Alert>
          <AlertTitle>已显示证券基本档案</AlertTitle>
          <AlertDescription className="flex flex-wrap items-center gap-3">
            <span>行情、代码历史和公司行动详情暂时无法读取。</span>
            <Button size="sm" type="button" variant="outline" onClick={() => setReloadVersion((version) => version + 1)}>
              重新读取资料
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      {instrument ? (
        <Card>
          <CardHeader className="p-5 pb-0">
            <h2 className="text-base font-semibold text-foreground">市场与交易所</h2>
          </CardHeader>
          <CardContent className="grid gap-4 p-5 md:grid-cols-2 lg:grid-cols-3">
            <WorkspaceInfoTile
              detail={`币种：${instrument.market.currency}；时区：${instrument.market.timezone}`}
              label="市场"
              value={instrument.market.name}
            />
            <WorkspaceInfoTile
              detail={`交易所代码：${instrument.exchange.code}`}
              label="交易所"
              value={instrument.exchange.name}
            />
            {marketKind === "stock" && listingBoard ? (
              <WorkspaceInfoTile label="上市板别" value={listingBoard} />
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {state.status === "ready" && instrument ? (
        <Card id="instrument-identity">
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground">证券身份与代码历史</h2>
              <CardDescription className="mt-2">
                永久 instrument_id 不随交易代码变化；历史代码按有效期追溯。
              </CardDescription>
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <Badge variant="secondary">{identifiers.length} 个标识版本</Badge>
              {isAdmin && accessToken ? (
                <SymbolChangeDialog
                  accessToken={accessToken}
                  currentSymbol={instrument.symbol}
                  market={instrument.market.code}
                  onCreated={async (application) => {
                    if (application.status === "applied") {
                      const newSymbol =
                        application.corporate_action.terms.new_symbol;
                      if (typeof newSymbol === "string") {
                        onSymbolApplied?.(newSymbol);
                        return;
                      }
                    }
                    setReloadVersion((version) => version + 1);
                  }}
                />
              ) : null}
            </div>
          </CardHeader>
          <CardContent className="flex flex-col gap-4 p-5">
            <div className="grid gap-4 md:grid-cols-3">
              <WorkspaceInfoTile
                detail="跨行情、研究、组合和公司行动保持不变"
                label="永久 instrument_id"
                value={instrument.id}
              />
              <WorkspaceInfoTile
                label="上市日期"
                value={instrument.listed_on ?? "尚未同步"}
              />
              <WorkspaceInfoTile
                label="退市日期"
                value={instrument.delisted_on ?? "未退市/尚未同步"}
              />
            </div>
            {identifiers.length > 0 ? (
              <DataTable aria-label="历史标识" rows={identifiers} pageSize={15} headerClassName="bg-muted/45"
                columns={[
                  { label: "标识", value: r => r.value },
                  { label: "来源", value: r => r.provider_code },
                  { label: "有效期", value: r => r.valid_from },
                  { label: "系统已知", value: r => r.known_at },
                ]}>
                {(shown) => shown.map((identifier) => (
                      <TableRow key={identifier.id}>
                        <TableCell>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono font-medium text-foreground">
                              {identifier.value}
                            </span>
                            <Badge variant="outline">
                              {identifierTypeText(identifier.identifier_type)}
                            </Badge>
                          </div>
                        </TableCell>
                        <TableCell>{identifier.provider_code}</TableCell>
                        <TableCell>
                          {identifier.valid_from} 至 {identifier.valid_to ?? "当前"}
                        </TableCell>
                        <TableCell>{formatChinaDateTime(identifier.known_at)}</TableCell>
                      </TableRow>
                    ))}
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
                  onReload={() =>
                    setReloadVersion((version) => version + 1)
                  }
                  onSymbolApplied={onSymbolApplied}
                />
              ) : null
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {state.status === "ready" && instrument ? (
        <Card id="corporate-actions">
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground">公司行动</h2>
              <CardDescription className="mt-2">
                仅展示当前已知的最新修订，分红、拆并股、配股、代码变更和退市均保留来源版本。
              </CardDescription>
            </div>
            <Badge variant="secondary">{corporateActions.length} 项</Badge>
          </CardHeader>
          <CardContent className="p-5">
            {corporateActions.length > 0 ? (
              <DataTable aria-label="公司行动" rows={corporateActions} pageSize={15} headerClassName="bg-muted/45"
                columns={[
                  { label: "公司行动", value: r => corporateActionTypeText(r.action_type) },
                  { label: "除权/生效日", value: r => r.ex_date },
                  { label: "条款", value: r => corporateActionTermsText(r.terms) },
                  { label: "已知时间与来源", value: r => r.known_at },
                ]}>
                {(shown) => shown.map((action) => (
                      <TableRow key={action.id}>
                        <TableCell>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-medium text-foreground">
                              {corporateActionTypeText(action.action_type)}
                            </span>
                            <Badge variant="outline">
                              {corporateActionStatusText(action.status)}
                            </Badge>
                          </div>
                        </TableCell>
                        <TableCell>{action.ex_date}</TableCell>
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
                    ))}
              </DataTable>
            ) : (
              <EmptyState title="暂无公司行动"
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

      {instrument && dataFreshness ? (
        <Card aria-labelledby="instrument-data-freshness" role="region">
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground" id="instrument-data-freshness">行情更新</h2>
            </div>
          </CardHeader>

          <CardContent className="p-5">
          <div className="grid gap-4 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <WorkspaceInfoTile
              label="最新交易日"
              value={dataFreshness.latest_trade_date ?? "-"}
            />
            <WorkspaceInfoTile
              label="预期交易日"
              value={dataFreshness.expected_latest_trade_date ?? "-"}
            />
            <WorkspaceInfoTile
              label="行情来源"
              value={dataFreshness.latest_provider_code ?? "-"}
            />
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

      {instrument ? (
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground">关联新闻公告</h2>
            </div>
            {newsArticles ? <span className="text-sm text-muted-foreground">{newsArticles.length} 条</span> : null}
          </CardHeader>

          <CardContent className="p-5">
          {newsArticles === undefined ? <LoadingState>正在读取关联新闻公告</LoadingState> : !newsArticles?.length ? (
            <EmptyState title={newsArticles ? "暂无关联新闻公告" : "暂时无法读取新闻公告"}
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
            <div className="flex flex-col gap-3">
              {newsArticles.map((article) => (
                <Card variant="flat" key={article.id}>
                  <CardContent className="p-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h3 className="font-medium text-foreground">{article.title}</h3>
                        {article.summary ? (
                          <p className="mt-2 text-sm leading-6 text-muted-foreground">
                            {article.summary}
                          </p>
                        ) : null}
                      </div>
                      <Badge variant="outline">重要性 {article.importance}</Badge>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2 text-sm text-muted-foreground">
                      <Badge variant="secondary">{article.source.code}</Badge>
                      <Badge variant="secondary">{newsEventTypeText(article.event_type)}</Badge>
                      {article.source_document.document_url ?? article.canonical_url ? (
                        <Button asChild size="sm" variant="outline">
                          <a
                            href={
                              article.source_document.document_url ??
                              article.canonical_url ??
                              undefined
                            }
                            rel="noreferrer noopener"
                            target="_blank"
                          >
                            查看原文
                          </a>
                        </Button>
                      ) : null}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
          </CardContent>
        </Card>
      ) : null}

      {instrument ? (
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-3 p-5 pb-0">
            <div>
              <h2 className="text-base font-semibold text-foreground">最近日 K</h2>
            </div>
            <span className="text-sm text-muted-foreground">{dailyBars.length} 条记录</span>
          </CardHeader>

          <CardContent className="p-5">
          {dailyBars.length === 0 ? (
            <EmptyState title={state.status === "partial" ? "暂时无法读取日 K 数据" : "暂无日 K 数据"}
              action={
                <DataRecoveryActionGroup
                  groupLabel="标的日 K 数据恢复路径"
                  primaryHref={marketCode.toUpperCase() === "CN" ? "/data/assets?item=cn_a_daily_bars" : "/data/assets"}
                  primaryLabel="查看行情数据"
                  secondaryHref="/data/sources"
                  secondaryLabel="检查数据源"
                />
              }
            >
              可在标准数据中核对已准备的行情范围和可用版本。
            </EmptyState>
          ) : (
            <DataTable aria-label="最近日 K" rows={dailyBars} pageSize={15} initialSort={{ column: 0, direction: "descending" }} headerClassName="bg-muted/45"
              columns={[
                { label: "交易日", value: r => r.trade_date },
                { label: "开盘", value: r => r.open },
                { label: "最高", value: r => r.high },
                { label: "最低", value: r => r.low },
                { label: "收盘", value: r => r.close },
                { label: "成交量", value: r => r.volume },
                { label: "成交额", value: r => r.amount },
              ]}>
              {(shown) => shown.map((bar) => (
                    <TableRow key={bar.id}>
                      <TableCell className="font-medium text-foreground">{bar.trade_date}</TableCell>
                      <TableCell className="tabular-nums">{formatMarketPrice(bar.open)}</TableCell>
                      <TableCell className="tabular-nums">{formatMarketPrice(bar.high)}</TableCell>
                      <TableCell className="tabular-nums">{formatMarketPrice(bar.low)}</TableCell>
                      <TableCell className="font-medium text-foreground">
                        {formatMarketPrice(bar.close)}
                      </TableCell>
                      <TableCell className="tabular-nums">{formatMarketVolume(bar.volume)}</TableCell>
                      <TableCell className="tabular-nums">{formatMarketMoney(bar.amount)}</TableCell>
                    </TableRow>
                  ))}
            </DataTable>
          )}
          </CardContent>
        </Card>
      ) : null}
    </PageStack>
  );
}
