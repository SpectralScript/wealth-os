"use client";
import { PlanReason } from "./plan-reason";
import { SignalTiming } from "./signal-timing";
import { InstrumentLink, instrumentLink } from "@/features/market/instrument-link";
import { AccountPerformance } from "./account-performance";
import { isRunDay, liveTrades } from "./live-trades";
import type { Trade } from "./replay-ledger";
import { TradeRecords } from "./trade-records";

import { signalStatus, signalLabels, executionSignals, orderKey, dividendMarginCodes, financingPercent, usesFinancing } from "./model";
import { useSecurityLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
  DialogHeader,
  DialogFooter,
} from "@/components/ui/dialog";
import { useQueryClient } from "@tanstack/react-query";
import { ValueTrack } from "@/components/visualization/value-track";
import {
  Copy,
  Wallet,
  ListChecks,
  ShieldCheck,
  ClockAlert,
  Clock3,
  ClipboardCheck,
  RefreshCw,
  CalendarDays,
  History,
  ChevronRight,
  ChartNoAxesCombined,
  Layers3,
  ReceiptText,
} from "lucide-react";
import Link from "next/link";
import { usePlanClock } from "./use-plan-clock";
import { useRef, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { SignalFills } from "./signal-fills";
import { SignalJournal } from "./signal-journal";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { StatementDecisionDialog } from "@/features/decisions/external-fact-forms";
import { BatchFacts } from "@/features/decisions/external-facts-workspace";
import { ManualFactsDialog } from "@/features/decisions/manual-fact-form";
import { type BatchDetail } from "@/lib/api/external-facts";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";

import { filledQuantity, QuickFills } from "./quick-fills";
import { FundingDialog } from "./funding";
import { AccountReview } from "./reconciliation";
import {
  daySignals,
  fillAction,
  planOpensAt,
  type Run,
  type Signal,
  type Stock,
  money,
  pct,
  signed,
} from "./model";

function SymbolLink({ stock }: { stock: Stock }) {
  const label = useSecurityLabel();
  return (
    <InstrumentLink symbol={stock.symbol} market={stock.market} name={stock.name} className="grid">
      <strong>{label(stock.symbol, stock.name, stock.market, "name")}</strong>
      <span className="text-xs text-muted-foreground">
        {stock.symbol} · {stock.industry}
      </span>
    </InstrumentLink>
  );
}

function CopySymbol({ symbol, name }: { symbol: string; name: string }) {
  const stockLabel = useSecurityLabel();
  const [label, setLabel] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(symbol.split(".")[0]);
      setLabel("已复制");
    } catch {
      setLabel("请手动复制");
    }
  }
  return (
    <Button
      variant="ghost"
      size="sm"
      aria-label={"复制证券代码 " + stockLabel(symbol, name)}
      onClick={copy}
      onBlur={() => setLabel("")}
    >
      <Copy />
      <span aria-live="polite">{label || "复制代码"}</span>
    </Button>
  );
}

export function RunPanel({
  initialTab,
  run,
  write,
  token,
  onSync,
  onPosted,
  syncing,
}: {
  initialTab?: "positions" | "account";
  run: Run;
  write: boolean;
  token: string;
  onSync: () => void;
  onPosted?: () => void;
  syncing: boolean;
}) {
  const [batch, setBatch] = useState<BatchDetail>();
  const client = useQueryClient();
  const live = run.mode === "live",
    actual = run.actual;
  const ledgerTrades = run.active ? actual?.trades_by_day : run.archived_trades;
  const trades = liveTrades(run);
  const [view, setTab] = useState<string>(initialTab ?? (run.paused && actual ? "ledger" : "plan"));
  const tab = view === "ledger" && !actual ? "plan" : view;
  const [filter, setFilter] = useState("");
  const auction = run.strategy.startsWith("DDR-");
  const showFinancing = usesFinancing(run);
  const financingPct = showFinancing ? run.financing_pct || financingPercent(run.strategy) : 0;
  const frozen = run.strategy.startsWith("DIV-G4-");
  const holdings = actual?.positions ?? run.positions;
  const scope =
    actual && run.account_id
      ? "?" + new URLSearchParams({ portfolio: actual.portfolio, account: run.account_id })
      : "";
  const ledger = scope ? "/decisions/external-facts" + scope : "";
  const status = signalStatus(run);
  const review = status?.kind === "review";
  const StatusIcon = review ? ClipboardCheck : status?.kind === "calculating" ? RefreshCw : Clock3;
  const latest = run.days.at(-1);
  const dividend = run.strategy.startsWith("DIV-");
  const today = todayChinaIsoDate();
  const cutoff = live && run.due ? planOpensAt(run.due) : 0;
  usePlanClock(cutoff);
  const expired = run.expired || Boolean(cutoff && Date.now() >= cutoff);
  const budget =
    dividend && run.active && !run.paused && !expired && !run.error ? run.auction_budget : undefined;
  const canAct =
    run.active &&
    !run.paused &&
    !expired &&
    !run.error &&
    !review &&
    run.due === today &&
    (!auction || latest?.auction_day === today) &&
    (!dividend || budget?.checked === true);
  const [posted, setPosted] = useState<string>();
  function confirmed(value: BatchDetail) {
    setPosted(value.id);
    setBatch(undefined);
    for (const prefix of [
      "external-fact-batches",
      "actual-accounts",
      "actual-positions",
      "actual-lots",
      "resonance",
    ])
      void client.invalidateQueries({ queryKey: [prefix] });
    onPosted?.();
  }
  const tabsRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<HTMLDivElement>(null);
  function switchView(value: string) {
    setFilter("");
    setTab(value);
    const root = viewRef.current;
    const nav = tabsRef.current;
    if (root && nav && root.getBoundingClientRect().top < nav.getBoundingClientRect().top - 1) {
      root.scrollIntoView?.({ block: "start" });
    }
  }
  function jumpTo(target: HTMLElement | null) {
    target?.focus({ preventScroll: true });
    target?.scrollIntoView?.({ block: "nearest" });
  }
  function showTrades(symbol: string) {
    switchView("trades");
    setFilter(symbol.split(".")[0]);
    requestAnimationFrame(() =>
      jumpTo(tabsRef.current?.querySelector<HTMLElement>('[aria-selected="true"]') ?? null),
    );
  }
  const [journal, setJournal] = useState({ scope: "all", choice: "", onlyChanges: false });
  function openReplay() {
    setJournal({ scope: "recent", choice: "", onlyChanges: false });
    switchView("days");
    requestAnimationFrame(() =>
      jumpTo(tabsRef.current?.querySelector<HTMLElement>('[aria-selected="true"]') ?? null),
    );
  }
  const [chosenDay, chooseDay] = useState("");
  const actionFor = (day: string) => fillAction(day, latest?.day);
  const opened = (day?: string) => !!day && Date.now() >= planOpensAt(day);
  const plansByDay = run.days.map((d) => ({ ...d, signals: daySignals(d) }));
  const older = plansByDay
    .slice()
    .reverse()
    .filter((d) => isRunDay(run, d) && opened(d.signals[0]?.due));
  const past = older.find((d) => d.signals[0].due === chosenDay) ?? older[0];
  const remaining = actual && past ? past.signals.filter((s) => filledQuantity(s, actual) < s.qty) : [];

  const quick = (plans: Signal[], label: string, primary = false) =>
    actual && write && run.account_id && !actual.pending_id && plans.length ? (
      <QuickFills
        feeAccount={run.fee_account ?? "credit"}
        book={actual}
        account={run.account_id}
        token={token}
        plans={plans}
        latestClose={latest?.day}
        primary={primary}
        label={label}
        financing={showFinancing}
        cashOnly={!showFinancing}
        onConfirmed={confirmed}
      />
    ) : null;
  // 截止后用本期计划对照成交，下一期即使为空也不再沿用旧计划。
  const plan = expired && run.error ? run.reference_signals ?? [] : run.signals;
  const signals = executionSignals(plan).map((s) => (s.due || !run.due ? s : { ...s, due: run.due }));
  const entryDate = run.due && run.due < today ? run.due : today;
  const pastPlans =
    plansByDay
      .slice()
      .reverse()
      .find((d) => d.account_id === run.account_id && d.signals.some((s) => s.due === entryDate))?.signals ??
    [];
  const entryPlans =
    run.due !== entryDate
      ? pastPlans
      : signals.length
        ? signals
        : run.error && !run.rebuild
          ? pastPlans.flatMap((s, index) => {
              const change = run.changes?.[s.symbol];
              if (change === undefined) return [s];
              if (!change || pastPlans.findIndex((p) => p.symbol === s.symbol) !== index) return [];
              return executionSignals([change]);
            })
          : [];
  const eligible = actual
    ? entryPlans.filter((s) => s.due === entryDate && filledQuantity(s, actual) < s.qty)
    : [];
  const [planFilter, setPlanFilter] = useState({ day: run.due, value: "全部" });
  const selected = planFilter.day === run.due ? planFilter.value : "全部";
  const progress = signals.map((signal) => {
    const filled = actual ? filledQuantity(signal, actual) : 0;
    const status =
      filled > signal.qty ? "超出计划" : filled === signal.qty ? "已录足" : filled ? "部分成交" : "未录入";
    const holding = holdings.find((p) => p.symbol.split(".")[0] === signal.symbol.split(".")[0]);
    const remainingQty = Math.max(0, signal.qty - filled);
    const future = (signal.due ?? run.due ?? "") > today && holding?.next_available != null;
    const sellable = future ? holding.next_available : holding?.available;
    const sellBlocked = signal.side === "卖出" && (sellable ?? holding?.qty ?? 0) < remainingQty;
    const actionable = !sellBlocked && canAct && !filled && (signal.due ?? run.due) === today;
    return { signal, filled, status, holding, remainingQty, future, sellable, sellBlocked, actionable };
  });
  const visible = progress.filter((p) =>
    selected === "未录足"
      ? p.filled < p.signal.qty
      : selected === "全部" ||
        selected === p.status ||
        selected === p.signal.side ||
        selected === p.signal.funding,
  );
  const complete = progress.filter((p) => p.filled >= p.signal.qty).length;
  const allowBatch = !run.paused && opened(entryDate);
  const showProgress = Boolean(actual && run.due && run.due <= today);
  const entry = (balancesOnly = false, trade?: Trade, day?: string) =>
    actual && write && run.account_id ? (
      <ManualFactsDialog
        feeAccount={run.fee_account ?? "credit"}
        token={token}
        portfolio={actual.portfolio}
        account={run.account_id}
        currency="CNY"
        accountName={actual.account}
        triggerVariant="outline"
        reconciliation={actual}
        financing={showFinancing}
        balancesOnly={balancesOnly}
        entryNotice={
          balancesOnly || trade
            ? undefined
            : (date) =>
                actionFor(date) === "补录"
                  ? "补录成交 · 已生成后续信号，确认后自动重算受影响的账本和信号。"
                  : "正常录入 · 后续信号将按已确认的成交和持仓生成。"
        }
        triggerLabel={
          day
            ? actionFor(day) + " " + day + " 成交"
            : trade
              ? "更正成交"
              : balancesOnly
                ? "资金与持仓对账"
                : "手动记账"
        }
        prefill={
          day
            ? { day }
            : trade?.trade_ref
              ? {
                  symbol: trade.symbol,
                  name: trade.name ?? undefined,
                  market: trade.market ?? "CN",
                  side: trade.side === "买入" ? "buy" : "sell",
                  correction: {
                    ref: trade.trade_ref,
                    principal: trade.financing_amount ?? "0",
                    day: trade.day,
                    time: trade.traded_at?.slice(11, 19) ?? "",
                    externalId: trade.external_id,
                    quantity: String(trade.qty),
                    price: String(trade.price),
                    commission: trade.commission,
                    tax: trade.tax,
                    transferFee: trade.transfer_fee,
                    otherFee: trade.other_fee,
                  },
                }
              : undefined
        }
        onSaved={(value) => {
          if (value.status === "confirmed") return confirmed(value);
          setPosted(undefined);
          if (value.status !== "blocked") setBatch(value);
          void client.invalidateQueries({ queryKey: ["external-fact-batches"] });
          void client.invalidateQueries({ queryKey: ["resonance"] });
        }}
      />
    ) : null;
  return (
    <>
      {run.delisted ? (
        <Alert>
          <AlertTitle>仅供回看</AlertTitle>
          <AlertDescription>
            策略已下架，不再更新信号。历史持仓和计划仅反映当时的记录。
            {run.bound && "归档后可解除账户绑定，不会改变实际持仓。"}
          </AlertDescription>
        </Alert>
      ) : status ? (
        <Alert role={review ? "alert" : "status"} variant={review ? "destructive" : "default"}>
          <StatusIcon aria-hidden className={review ? undefined : "text-primary"} />
          <AlertTitle>{signalLabels[status.kind]}</AlertTitle>
          <AlertDescription className="grid gap-2 justify-items-start">
            <span>{status.reason}</span>
            <SignalTiming run={run} detail />
            {review && status.action === "ledger" && ledger && (
              <Button variant="outline" size="sm" asChild>
                <Link href={actual?.pending_id ? ledger + "&batch=" + actual.pending_id : ledger}>
                  核对账户流水
                </Link>
              </Button>
            )}
            {review && status.action === "source" && (
              <Button variant="outline" size="sm" asChild>
                <Link href="/data/sources">检查数据源</Link>
              </Button>
            )}
          </AlertDescription>
        </Alert>
      ) : null}
      {posted && ledger && (
        <InlineGroup role="status" className="rounded-lg bg-accent px-3 py-1 text-sm">
          已确认入账
          <Button asChild size="sm" variant="link">
            <Link href={ledger + "&batch=" + posted}>查看本次流水</Link>
          </Button>
          <Button size="sm" variant="ghost" className="ml-auto" onClick={() => setPosted(undefined)}>
            知道了
          </Button>
        </InlineGroup>
      )}
      <Tabs
        ref={viewRef}
        className="scroll-mt-[var(--workspace-bar-height)]"
        value={tab}
        onValueChange={switchView}
      >
        <TabsList
          ref={tabsRef}
          level={2}
          aria-label="实盘工作区"
          className="grid grid-cols-3 gap-1 bg-card sticky top-[var(--workspace-bar-height)] z-10 lg:flex [&>button]:min-h-11 [&>button]:px-1 sm:[&>button]:px-3 [&_svg]:size-4 max-sm:[&_svg]:hidden"
        >
          <TabsTrigger value="plan">
            <ListChecks aria-hidden />
            交易计划
          </TabsTrigger>
          <TabsTrigger value="days">
            <CalendarDays aria-hidden />
            每日信号
          </TabsTrigger>
          <TabsTrigger value="positions">
            <Layers3 aria-hidden />
            持仓跟踪<span className="tabular-nums">{holdings.length}</span>
          </TabsTrigger>
          {live && (
            <TabsTrigger value="trades">
              <ReceiptText aria-hidden />
              已确认成交
              {ledgerTrades && <span className="hidden tabular-nums xl:inline">{trades.length}</span>}
            </TabsTrigger>
          )}
          <TabsTrigger value="account">
            <ChartNoAxesCombined aria-hidden />
            账户走势
          </TabsTrigger>
          {actual && (
            <TabsTrigger value="ledger">
              <Wallet aria-hidden />
              账户与记账
            </TabsTrigger>
          )}
        </TabsList>
        <TabsContent value="plan">
          {run.paused ? (
            <EmptyState title="已暂停实盘跟踪">
              暂停期间可继续记账。请在「管理策略」恢复跟踪后查看新计划。
            </EmptyState>
          ) : (
            <>
              <CardHeader layout="toolbar" className="px-0 pt-1">
                <div>
                  <CardTitle>
                    {!run.active
                      ? "归档时计划"
                      : expired && run.due
                        ? run.due + " 开盘计划 · 成交对照"
                        : run.error
                          ? "上次计划"
                          : run.due
                            ? run.due + (dividend && !budget?.checked ? " 盘前草案" : " 开盘计划")
                            : "等待盘后信号"}
                  </CardTitle>
                  <InlineGroup className="mt-1 text-xs tabular-nums text-muted-foreground">
                    {signals.length > 0 && (
                      <strong className="text-foreground">
                        买入 {signals.filter((s) => s.side === "买入").length} 笔 · 卖出{" "}
                        {signals.filter((s) => s.side === "卖出").length} 笔
                      </strong>
                    )}
                    {latest && <span>{latest.day} 收盘</span>}
                    <span>券商下单 · 此处仅记账</span>
                    {run.due && <span>{run.due} 开盘计划截止 09:25（北京时间）</span>}
                  </InlineGroup>
                </div>
                <InlineGroup className="max-sm:w-full max-sm:[&>button]:grow">
                  {allowBatch &&
                    eligible.length > 0 &&
                    quick(
                      eligible,
                      actionFor(entryDate) +
                        (entryDate === today ? "今日" : " " + entryDate + " ") +
                        "成交（" +
                        eligible.length +
                        "）",
                      true,
                    )}
                  {actual && entry()}
                </InlineGroup>
              </CardHeader>
              <CardContent layout="grid" spacing="compact" className="px-0 pb-0">
                {!review && (budget || (expired && signals.length > 0)) && (
                  <InlineGroup
                    justify="between"
                    role="status"
                    className={
                      "rounded-lg px-3 py-2 text-sm " + (budget?.checked ? "bg-muted/60" : "bg-warning/10")
                    }
                  >
                    <InlineGroup className="gap-1.5">
                      {budget?.checked ? (
                        <ShieldCheck className="size-4 text-success" aria-hidden />
                      ) : (
                        <ClockAlert className="size-4 text-warning" aria-hidden />
                      )}
                      <strong>
                        {expired
                          ? "计划已过期"
                          : !budget?.checked
                            ? "等待当日盘前核验"
                            : status?.kind === "waiting"
                              ? "部分委托已核验"
                              : "已通过当日盘前核验"}
                      </strong>
                      <span>
                        {expired
                          ? "请勿沿用过期计划，按券商回报记账。"
                          : budget?.checked
                            ? "先核对券商未撤委托和实际成交，避免重复下单。"
                            : "暂勿委托。"}
                      </span>
                    </InlineGroup>
                    {budget && (
                      <span className="font-medium tabular-nums">
                        预留现金 {money(budget.cash)} 元（含费用）
                        {financingPct > 0 && <> · 计划融资 {money(budget.loan)} 元</>}
                      </span>
                    )}
                  </InlineGroup>
                )}
                {expired && run.due && opened(run.due) && (
                  <p className="text-xs text-muted-foreground">
                    {actionFor(run.due) === "录入"
                      ? "正常录入 · 下次信号按实际持仓生成"
                      : "已生成后续信号，补录后自动重算。"}
                  </p>
                )}
                {live && !status && <SignalTiming run={run} detail />}
                {run.signal_replay && (
                  <InlineGroup justify="between" className="gap-1 rounded-lg bg-accent px-2 py-1">
                    <InlineGroup className="text-sm">
                      <History aria-hidden className="size-4 text-primary" />
                      <strong>最近重算 · {run.signal_replay.count} 个交易日</strong>
                      <span className="tabular-nums">
                        {run.signal_replay.start} 至 {run.signal_replay.end}
                      </span>
                    </InlineGroup>
                    <InlineGroup className="shrink-0">
                      <Button
                        size="sm"
                        variant="ghost"
                        className="gap-1 px-1 text-primary"
                        onClick={openReplay}
                      >
                        查看重算记录
                        <ChevronRight aria-hidden />
                      </Button>
                    </InlineGroup>
                  </InlineGroup>
                )}
                {showFinancing && run.phase && run.financing_locked_until && <p>本场沿用原计划，新比例在下次收盘生效。</p>}
                {showFinancing && run.phase &&
                  run.financing &&
                  !run.error &&
                  !run.financing_locked_until &&
                  run.financing.excess > 0.005 && (
                    <strong className="text-sm text-warning">
                      暂停买入，请核对并偿还超限负债 {money(run.financing.excess)} 元。
                    </strong>
                  )}
                {frozen && latest?.shadow_active && (
                  <p className="text-sm text-warning">本次参考 50 万元影子组合，仅登记本人真实成交。</p>
                )}
                {financingPct > 0 && (
                  <p className="text-sm">
                    按券商实际额度执行，现金和融资分笔回填。
                    {dividendMarginCodes.includes(run.strategy) &&
                      "合约到期前 15 天暂停买入并安排还款，展期未通过时提前处理。"}
                  </p>
                )}
                <InlineGroup justify="between">
                  <PlanReason showFinancing={showFinancing} reason={run.reason} budget={!!budget}>
                    <section className="grid gap-2 text-sm leading-relaxed">
                      <h3 className="font-semibold text-primary">委托与资金</h3>
                      {run.checked && <p>最近检查　{formatChinaDateTime(run.checked)}（北京时间）</p>}
                      {run.phase && (
                        <p>
                          第 {run.phase} 调仓周。
                          {showFinancing && <>当前融资上限 {financingPct}%。</>}
                          {showFinancing && run.financing && !run.error && !run.financing_locked_until && (
                            <>
                              等效本金 {money(run.financing.target)} 元。
                              {!dividend && <>计划借入上限 {money(run.financing.planned ?? 0)} 元。</>}
                            </>
                          )}
                        </p>
                      )}
                      {auction && (
                        <p>
                          竞价前预留 {money(run.signals.reduce((v, s) => v + (s.reserved ?? 0), 0))}{" "}
                          元，含费用缓冲。
                        </p>
                      )}
                      {(auction || run.phase) && <p>不预支本次卖出回款。</p>}
                      {frozen && (
                        <p>
                          当前使用 {run.target_day ?? "待更新"} 周目标
                          {run.reference_capital ? `，参考本金 ${run.reference_capital / 10000} 万元` : ""}。
                          请按盘前核验后的数量和限价手动委托。切换前先暂停跟踪。
                        </p>
                      )}
                      {showFinancing && dividendMarginCodes.includes(run.strategy) ? (
                        <p>
                          {run.strategy === "DIV-G4-J40" &&
                            "单股买入按净资产的 40% 限制，每周超过 45% 时计划减至 40%。"}
                          仅高频入选股可融资，最高为净资产的 100%。防御期停止融资，国债只用现金。
                        </p>
                      ) : (
                        financingPct > 0 && (
                          <p>融资余额上限为净资产的 {financingPct}%，另受券商实际额度约束。</p>
                        )
                      )}
                      <p>
                        <strong>限价</strong>
                        　买入时可接受的最高价，卖出时可接受的最低价。实际成交以券商回报为准。
                      </p>
                    </section>
                    <section className="grid gap-2 border-t pt-3 text-sm leading-relaxed">
                      <h3 className="font-semibold text-primary">成交与记账</h3>
                      <p>
                        <strong>分笔或计划外成交</strong>
                        　使用「手动记账」。已确认的现金成交可在「已确认成交」中更正。
                      </p>
                      <p>
                        <strong>全部未成交</strong>
                        　通过「资金与持仓对账」确认当日余额和可卖数量，无需填写成交。
                      </p>
                      <p className="text-xs text-muted-foreground">
                        信号时间均为北京时间。休市或数据未齐时可能不产生新信号。
                      </p>
                    </section>
                  </PlanReason>
                  {syncing && !status && <LoadingState inline>正在同步</LoadingState>}
                </InlineGroup>
                {progress.length > 0 && (
                  <InlineGroup justify="between" spacing="default">
                    {showProgress && (
                      <div className="grid min-w-0 flex-1 basis-72 gap-2 text-sm tabular-nums">
                        <InlineGroup justify="between">
                          <span>
                            计划数量已录足{" "}
                            <strong>
                              {complete} / {progress.length}
                            </strong>{" "}
                            笔
                          </span>
                          {((complete > 0 && complete < progress.length) || selected === "未录足") && (
                            <Button
                              size="sm"
                              variant="secondary"
                              aria-pressed={selected === "未录足"}
                              onClick={() =>
                                setPlanFilter({
                                  day: run.due,
                                  value: selected === "未录足" ? "全部" : "未录足",
                                })
                              }
                            >
                              {selected === "未录足"
                                ? "查看全部计划"
                                : "只看未录足 " + (progress.length - complete)}
                            </Button>
                          )}
                        </InlineGroup>
                        <ValueTrack value={complete} scale={progress.length} />
                      </div>
                    )}
                    <InlineGroup role="group" aria-label="筛选计划" className="gap-1">
                      {[
                        "全部",
                        "买入",
                        ...(financingPct ? ["现金买入", "融资买入"] : []),
                        "卖出",
                        ...(showProgress ? ["未录入", "部分成交", "已录足", "超出计划"] : []),
                      ].map((value) => {
                        const count = progress.filter(
                          (p) =>
                            value === "全部" ||
                            value === p.status ||
                            value === p.signal.side ||
                            value === p.signal.funding,
                        ).length;
                        if (!count && selected !== value) return null;
                        return (
                          <Button
                            key={value}
                            size="sm"
                            variant={selected === value ? "secondary" : "ghost"}
                            className={
                              selected === value
                                ? "bg-primary/10 text-primary"
                                : value === "超出计划"
                                  ? "text-warning"
                                  : undefined
                            }
                            aria-pressed={selected === value}
                            onClick={() => setPlanFilter({ day: run.due, value })}
                          >
                            {value} {count}
                          </Button>
                        );
                      })}
                    </InlineGroup>
                  </InlineGroup>
                )}
                {progress.length > 0 && !visible.length && (
                  <EmptyState
                    title="此条件下没有计划"
                    action={
                      <Button
                        variant="outline"
                        onClick={() => setPlanFilter({ day: run.due, value: "全部" })}
                      >
                        清除筛选
                      </Button>
                    }
                  />
                )}
                <PagedItems items={visible} label="开盘计划" size={6} key={run.due + selected}>
                  {(items) =>
                    items.map(({ signal, filled, status, holding, remainingQty, future, sellable, sellBlocked, actionable }) => {
                      return (
                        <Card density="compact" variant="inset" key={orderKey(signal)}>
                          <CardContent className="grid min-w-0 items-center gap-3 lg:grid-cols-[minmax(10rem,1fr)_minmax(0,2.4fr)_minmax(10rem,1fr)]">
                            <div className="flex flex-wrap items-center gap-3">
                              <Badge
                                variant="outline"
                                className={
                                  signal.funding === "融资买入"
                                    ? "border-warning/30 bg-warning/10 text-warning"
                                    : signal.side === "买入"
                                      ? "border-primary/30 bg-primary/10 text-primary"
                                      : "border-chart-2/30 bg-chart-2/10"
                                }
                              >
                                {signal.funding ?? signal.side}
                              </Badge>
                              {signal.manual ? <Badge variant="outline">人工调整</Badge> : null}
                              <SymbolLink stock={signal} />
                            </div>
                            <div className="grid min-w-0 gap-1 text-sm tabular-nums">
                              <FactGrid
                                columns={3}
                                className="grid-cols-[1fr_1fr_1.5fr] gap-2 sm:grid-cols-[1fr_1fr_1.5fr] [&_dt]:flex [&_dt]:items-end [&_dt]:flex-1 [&_dd]:font-semibold"
                                aria-label={signal.symbol + " 委托明细"}
                              >
                                <Fact label={live ? "计划数量" : "数量"}>
                                  {signal.qty} {signal.symbol.startsWith("5") ? "份" : "股"}
                                </Fact>
                                <Fact
                                  label={signal.limit ? (run.phase && !frozen && signal.symbol !== "511010.SH" ? "保护价" : "限价") : "方式"}
                                >
                                  {signal.limit
                                    ? signal.limit.toFixed(signal.symbol.startsWith("5") ? 3 : 2) + " 元"
                                    : "开盘卖出"}
                                </Fact>
                                {signal.limit ? (
                                  <Fact
                                    label={
                                      signal.reserved ? "现金预留（含费用缓冲）" : "参考金额（未含费用）"
                                    }
                                  >
                                    {money(signal.reserved || signal.limit * signal.qty)} 元
                                  </Fact>
                                ) : (
                                  <Fact label="收盘价">{money(signal.close)} 元</Fact>
                                )}
                              </FactGrid>
                              <InlineGroup className="gap-y-0.5 text-xs text-muted-foreground">
                                {live && actual && (
                                  <>
                                    <span>
                                      持有 {holding?.qty ?? 0} · {future ? "下个交易日可卖" : "可卖"}{" "}
                                      {holding ? (sellable ?? "未知") : 0}
                                    </span>
                                    {!expired && (
                                      <span
                                        className={
                                          filled || sellBlocked ? "font-medium text-warning" : undefined
                                        }
                                      >
                                        {filled
                                          ? "已有成交，请核对委托"
                                          : sellBlocked
                                            ? "可卖不足，请核对持仓"
                                            : actionable
                                              ? dividend && signal.symbol === "511010.SH" ? "待委托" : "待券商核对"
                                              : "仅供核对"}
                                      </span>
                                    )}
                                  </>
                                )}
                                {signal.limit ? <span>收盘 {money(signal.close)} 元</span> : null}
                              </InlineGroup>
                              <p className="text-xs leading-relaxed text-muted-foreground [overflow-wrap:anywhere]">
                                {signal.reason}
                              </p>
                            </div>
                            {signal.ratio != null && !signal.manual ? (
                              <div className="text-xs lg:col-start-2">
                                量比 {signal.ratio.toFixed(2)} 倍<br />
                                价格位置 {pct(signal.position ?? 0)}
                                <br />
                                目标仓位 {pct(signal.weight ?? 0)}
                              </div>
                            ) : null}
                            {live && actual ? (
                              <div className="grid gap-2 lg:col-start-3 lg:row-start-1">
                                {showProgress && (
                                  <div className="grid gap-1.5 text-xs tabular-nums">
                                    <InlineGroup justify="between">
                                      <strong
                                        className={
                                          status === "超出计划"
                                            ? "text-warning"
                                            : status === "已录足"
                                              ? "text-success"
                                              : undefined
                                        }
                                      >
                                        {status}
                                      </strong>
                                      <span>
                                        {filled} / {signal.qty} {signal.symbol.startsWith("5") ? "份" : "股"}
                                      </span>
                                    </InlineGroup>
                                    <ValueTrack value={filled} scale={signal.qty} />
                                    {filled > 0 && filled !== signal.qty && (
                                      <span className="text-muted-foreground">
                                        同向已成交 {filled} ·{" "}
                                        {remainingQty
                                          ? "未成交 " + remainingQty
                                          : "超出计划 " + (filled - signal.qty)}{" "}
                                        {signal.symbol.startsWith("5") ? "份" : "股"}
                                      </span>
                                    )}
                                  </div>
                                )}
                                <InlineGroup justify="end">
                                  {filled > 0 && ledgerTrades && (
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => showTrades(signal.symbol)}
                                    >
                                      查成交
                                    </Button>
                                  )}
                                  {actionable ? (
                                    <CopySymbol symbol={signal.symbol} name={signal.name} />
                                  ) : null}
                                  {remainingQty > 0 && opened(signal.due)
                                    ? quick(
                                        [signal],
                                        actionFor(signal.due) +
                                          (financingPct ? (signal.funding ?? signal.side) : signal.side),
                                      )
                                    : null}
                                </InlineGroup>
                              </div>
                            ) : null}
                            {live && <SignalFills signal={signal} trades={trades}
                              correct={write && run.active && !actual?.pending_id ? t => entry(false, t) : undefined} />}
                          </CardContent>
                        </Card>
                      );
                    })
                  }
                </PagedItems>
                {!signals.length && !status ? (
                  <p className="text-sm text-muted-foreground">
                    {run.error
                      ? "数据不完整，无法判断是否有信号。"
                      : run.changes && Object.keys(run.changes).length
                        ? "本次计划已跳过，可在「管理策略」中撤销调整。"
                        : !latest
                          ? "尚无收盘记录，等待首次信号计算。"
                          : holdings.length
                            ? "暂无新的退出计划，继续跟踪持仓。"
                            : "本次没有可执行订单，等待下一个交易日。"}
                  </p>
                ) : null}
              </CardContent>
            </>
          )}
        </TabsContent>
        {actual && (
          <TabsContent value="ledger">
            {run.paused && <SignalTiming run={run} detail />}
            <CardHeader layout="toolbar" className="px-0 pt-1">
              <div>
                <CardTitle>账户与记账 · {actual.account}</CardTitle>
                <CardDescription>
                  {actual.as_of ? "已确认至 " + actual.as_of : "尚无后续流水"} · 仅跟踪本账户
                </CardDescription>
              </div>
              <InlineGroup
                align="stretch"
                className="max-sm:grid max-sm:w-full max-sm:grid-cols-[1fr_auto_1fr] max-sm:gap-1 max-sm:[&>button]:px-1 max-sm:[&>button>svg]:hidden"
              >
                {write && run.account_id ? (
                  <FundingDialog
                    latestClose={latest?.day}
                    due={run.due}
                    book={actual}
                    account={run.account_id}
                    financing={showFinancing}
                    token={token}
                    onConfirmed={confirmed}
                  />
                ) : null}
                {entry(true)}
                {entry()}
              </InlineGroup>
            </CardHeader>
            <CardContent layout="grid" className="px-0 pb-0">
              {actual.confirmed_at ? (
                <p className="text-sm text-muted-foreground">
                  账本确认于 {formatChinaDateTime(actual.confirmed_at)} ·{" "}
                  {run.paused
                    ? "跟踪已暂停，恢复后自动更新"
                    : run.awaiting_close
                      ? "等待收盘"
                      : run.sync_basis?.posting === actual.posting && run.sync_basis?.calculated_at
                        ? "已于 " +
                          formatChinaDateTime(run.sync_basis.calculated_at) +
                          " 按 " +
                          run.sync_basis.close_day +
                          " 收盘数据更新"
                        : "正在核对账本"}
                </p>
              ) : null}
              <AccountReview run={run}>
                {write && past ? (
                  <div className="grid gap-3 rounded-lg bg-muted/40 p-3">
                    <InlineGroup align="end" spacing="default">
                      <DatePickerField
                        fieldClassName="min-w-0 flex-1 basis-48"
                        label="计划成交日期"
                        id="late-fill-day"
                        value={past.signals[0].due}
                        onChange={chooseDay}
                        availableDates={older.map(d => d.signals[0].due)}
                        dayNotes={new Map(older.map(d => [d.signals[0].due, d.signals.length + " 笔"]))}
                      />
                      {remaining.length ? (
                        <div key={past.signals[0].due}>
                          {quick(remaining, "按计划" + actionFor(past.signals[0].due))}
                        </div>
                      ) : (
                        <span className="text-sm text-muted-foreground">计划数量已录足</span>
                      )}
                    </InlineGroup>
                    <PagedItems key={past.signals[0].due} items={past.signals} size={5} label="开盘计划">
                      {(rows) =>
                        rows.map((s) => (
                          <div
                            className="flex flex-wrap justify-between gap-1 text-sm tabular-nums"
                            key={orderKey(s)}
                          >
                            {instrumentLink(s.symbol, s.name)} {s.funding ?? s.side}{" "}
                            {filledQuantity(s, actual)}/{s.qty}
                            {s.symbol.startsWith("5") ? " 份" : " 股"}
                            <div className="w-full">
                              <SignalFills context="ledger" signal={s} trades={trades}
                                correct={write && !actual.pending_id ? t => entry(false, t) : undefined}
                                record={quick([s], actionFor(s.due) + (s.funding ?? s.side))} />
                            </div>
                          </div>
                        ))
                      }
                    </PagedItems>
                    <p className="text-xs text-muted-foreground">
                      已录数量 / 计划数量 · 计划外成交请用「手动记账」。
                    </p>
                  </div>
                ) : null}
              </AccountReview>
              {scope && (
                <InlineGroup align="stretch">
                  <Button asChild variant="outline" size="sm">
                    <Link href={ledger}>查看流水与冲销</Link>
                  </Button>
                  <Button asChild variant="outline" size="sm">
                    <Link href={"/portfolio/performance" + scope}>估值与绩效</Link>
                  </Button>
                  <Button asChild variant="outline" size="sm">
                    <Link href={"/risk/exposures" + scope}>组合风险</Link>
                  </Button>
                </InlineGroup>
              )}
            </CardContent>
          </TabsContent>
        )}
        <TabsContent value="account">
          <CardContent className="px-0">
            <AccountPerformance
              showFinancing={showFinancing}
              showReturn={live || initialTab === "account"}
              days={run.days}
              capital={run.capital}
              live={live}
              openingFlow={run.opening_flow}
              start={run.start_on}
            />
          </CardContent>
        </TabsContent>
        {live && (
          <TabsContent value="trades">
            <CardContent layout="stack" className="px-0">
              {trades.length ? (
                <>
                  <p className="text-sm text-muted-foreground">
                    {run.active ? "当前账本" : "归档时账本"}
                    全部已确认成交，含跟踪前记录。成交额不含费用。{showFinancing && "融资金额按实际登记展示。"}
                  </p>
                  <TradeRecords
                    showFinancing={showFinancing}
                    key={filter}
                    live
                    correction={(trade) => entry(false, trade)}
                    trades={trades}
                    initialSearch={filter}
                  />
                </>
              ) : (
                <EmptyState title={ledgerTrades ? "暂无已确认成交" : "未载入成交账本"}>
                  {run.archive_error ?? "仅展示已确认流水，开盘计划不计作成交。"}
                </EmptyState>
              )}
              {scope && (
                <Button asChild variant="outline">
                  <Link href={ledger}>查看账户流水</Link>
                </Button>
              )}
            </CardContent>
          </TabsContent>
        )}
        <TabsContent value="positions">
          {holdings.length ? (
            <PagedItems items={holdings} label="账户持仓">
              {(visible) => (
                <Table scrollLabel="个股跟踪">
                  <TableHeader>
                    <TableRow>
                      <TableHead>证券</TableHead>
                      <TableHead>成交明细</TableHead>
                      <TableHead>买入日</TableHead>
                      {[
                        "股 / 份",
                        ...(live ? ["账本可卖"] : []),
                        "成本",
                        "收盘",
                        "市值（元）",
                        "浮盈亏（元）",
                        "浮盈亏率",
                        "持仓模块",
                        "持有 / 期限（交易日）",
                        "止损参考",
                        "止盈参考",
                      ].map((k) => (
                        <TableHead numeric key={k}>
                          {k}
                        </TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {visible.map((pos) => {
                      const mark = run.positions.find(
                        (p) => p.symbol === pos.symbol && p.bought === pos.bought,
                      );
                      const gain = mark && !mark.stale && pos.cost ? mark.close / pos.cost - 1 : null;
                      return (
                        <TableRow key={pos.symbol}>
                          <TableCell>
                            <SymbolLink stock={pos} />
                          </TableCell>
                          <TableCell>
                            <Button
                              variant="outline"
                              size="sm"
                              disabled={!ledgerTrades}
                              onClick={() => showTrades(pos.symbol)}
                            >
                              查看成交
                            </Button>
                          </TableCell>
                          <TableCell>{pos.bought}</TableCell>
                          <TableCell numeric>{pos.qty}</TableCell>
                          {live ? <TableCell numeric>{pos.available ?? "—"}</TableCell> : null}
                          <TableCell numeric>{pos.cost.toFixed(3)}</TableCell>
                          <TableCell numeric>
                            {mark?.stale ? "停牌" : mark ? money(mark.close) : "待收盘"}
                          </TableCell>
                          <TableCell numeric>
                            {mark && !mark.stale ? money(pos.qty * mark.close) : "—"}
                          </TableCell>
                          <TableCell numeric>
                            {gain == null ? "—" : money(gain * pos.cost * pos.qty)}
                          </TableCell>
                          <TableCell
                            numeric
                            className={
                              gain && gain > 0
                                ? "text-market-rise"
                                : gain && gain < 0
                                  ? "text-market-fall"
                                  : ""
                            }
                          >
                            {gain == null ? "—" : signed(gain)}
                          </TableCell>
                          <TableCell numeric>
                            {mark?.leg ??
                              (run.phase
                                ? pos.symbol.startsWith("5")
                                  ? "国债"
                                  : "红利"
                                : auction
                                  ? pos.symbol.startsWith("5")
                                    ? "闲资"
                                    : "—"
                                  : "共振")}
                          </TableCell>
                          <TableCell numeric>
                            {mark?.age != null ? mark.age + " / " + (mark.term ?? "—") : "—"}
                          </TableCell>
                          <TableCell numeric>
                            {auction || run.phase
                              ? "—"
                              : ((pos.signal_cost ?? pos.cost) * (1 - (run.rules?.loss ?? 5) / 100)).toFixed(
                                  3,
                                )}
                          </TableCell>
                          <TableCell numeric>
                            {auction || run.phase
                              ? "—"
                              : (
                                  (pos.signal_cost ?? pos.cost) *
                                  (1 + (run.rules?.take ?? 1.5) / 100)
                                ).toFixed(3)}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              )}
            </PagedItems>
          ) : (
            <EmptyState
              title="当前空仓"
              action={
                run.active && !run.paused && write ? (
                  <Button disabled={syncing} variant="outline" onClick={() => onSync()}>
                    同步记录
                  </Button>
                ) : undefined
              }
            >
              {live ? "仅展示已确认的真实持仓。" : "回放期末没有持仓。"}
            </EmptyState>
          )}
        </TabsContent>
        <TabsContent value="days">
          <SignalJournal
            selection={journal}
            onSelect={setJournal}
            run={run}
            write={write}
            syncing={syncing}
            quick={quick}
            trades={trades}
            correct={(trade) => entry(false, trade)}
            manual={(day) => entry(false, undefined, day)}
          />
        </TabsContent>
      </Tabs>
      {batch && actual && run.account_id && (
        <Dialog
          open
          onOpenChange={(open) => {
            if (!open) setBatch(undefined);
          }}
        >
          <DialogContent size="detail">
            <DialogHeader>
              <DialogTitle>核对券商记录</DialogTitle>
              <DialogDescription>
                {actual.account} · {run.strategy} · 确认入账后自动更新账本和受影响的信号。
              </DialogDescription>
            </DialogHeader>
            <BatchFacts showFinancing={showFinancing} batch={batch} account={{ id: run.account_id, portfolio_id: actual.portfolio }} />
            <DialogFooter>
              {write && batch.status === "review" ? (
                <StatementDecisionDialog
                  key={batch.id}
                  token={token}
                  batch={batch}
                  action="confirm"
                  suggestedReason="已核对券商记录与账户余额"
                  onSaved={confirmed}
                />
              ) : null}
              <Button variant="outline" onClick={() => setBatch(undefined)}>
                返回当前视图
              </Button>
              <Button variant="outline" asChild>
                <Link href={ledger + "&batch=" + batch.id}>查看流水与冲销记录</Link>
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      )}
    </>
  );
}
