import { SignalFills } from "./signal-fills";
import { PlanReason } from "./plan-reason";
import { ChevronLeft, ChevronRight, GitCompareArrows } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { PagedItems } from "@/components/ui/paged-items";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { instrumentLink } from "@/features/market/instrument-link";
import { formatChinaDateTime } from "@/lib/time";

import { performanceRows } from "./account-performance";
import { executionGaps } from "./live-trades";
import { signalStatus, usesFinancing, orderLabel, executionSignals, daySignals, fillAction, planOpensAt, money, type Run, type Signal } from "./model";
import type { Trade } from "./replay-ledger";
import { filledQuantity } from "./quick-fills";

type Day = Run["days"][number];

function profitAmount(value?: number | null) {
  if (value == null) return "—";
  const amount = Math.abs(value) < 0.005 ? 0 : value;
  return <span className={amount > 0 ? "text-market-rise" : amount < 0 ? "text-market-fall" : undefined}>
    {amount > 0 ? "+" : ""}{money(amount)}
  </span>;
}

function comparison(day: Day) {
  if (day.backfilled) return undefined;
  const before = day.issued ? day.execution ?? day.issued : day.execution ? day.signals : day.before_replay;
  return before && executionSignals(before);
}

// 同证券可能有多笔不同资金来源的计划，逐笔匹配且不依赖返回顺序。
function differences(before: Signal[], after: Signal[]) {
  const key = (s: Signal) => JSON.stringify([
    s.symbol, s.side, s.qty, s.limit, s.funding, s.due,
    s.parts?.map(p => [p.funding, p.qty]),
  ]);
  const outstanding = new Map<string, Signal[]>();
  for (const s of before) {
    const id = key(s);
    const orders = outstanding.get(id) ?? [];
    orders.push(s);
    outstanding.set(id, orders);
  }
  const added = after.filter(s => !outstanding.get(key(s))?.pop());
  const removed = [...outstanding.values()].flat();
  const labels = new Map<Signal, string>();
  // 数量或限价变化只在同一天、同方向、同资金来源且能唯一匹配时标为调整。
  const sameOrder = (a: Signal, b: Signal) => a.symbol === b.symbol && a.due === b.due
    && a.side === b.side && a.funding === b.funding;
  for (const order of removed) labels.set(order, "已移除");
  for (const order of added) {
    const matches = removed.filter(old => sameOrder(old, order));
    if (matches.length === 1 && added.filter(next => sameOrder(next, order)).length === 1) {
      labels.set(matches[0], "调整前");
      labels.set(order, "已调整");
    } else {
      labels.set(order, "新增");
    }
  }
  return { before: removed, after: added, labels };
}

function Plan({ title, signals, changed, filtered, labels, primary, details }: {
  details?: (signal: Signal) => ReactNode;
  labels?: Map<Signal, string>; primary?: boolean;
  title: string; signals: Signal[]; changed?: Signal[]; filtered: boolean;
}) {
  const visible = filtered && changed ? changed : signals;
  const buys = signals.filter(s => s.side === "买入").length;
  return (
    <section className={primary
      ? "grid min-w-0 content-start gap-2 rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm"
      : "grid min-w-0 content-start gap-2 rounded-lg border p-3 text-sm"}>
      <h3 className="font-medium">{title} · 买入 {buys} 笔 · 卖出 {signals.length - buys} 笔</h3>
      {!visible.length && <p className="text-muted-foreground">
        {filtered ? "此侧没有差异委托" : "无买卖信号"}
      </p>}
      <PagedItems key={String(filtered)} items={visible} label={title} size={6}>
        {items => items.map((s,i) => (
          <div key={s.symbol + i} className="grid gap-1 border-t py-2 tabular-nums">
            <InlineGroup>
              {labels?.has(s) && <Badge variant="outline" className={primary ? "text-primary" : "text-muted-foreground"}>{labels.get(s)}</Badge>}
              <Badge variant={s.side === "买入" ? "secondary" : "outline"}>{s.funding ?? s.side}</Badge>
              {instrumentLink(s.symbol,s.name)}
              <strong>{s.qty} {s.symbol.startsWith("5") ? "份" : "股"}</strong>
              {s.limit ? "限价 " + s.limit.toFixed(s.symbol.startsWith("5") ? 3 : 2) + " 元" : "开盘卖出"}
            </InlineGroup>
            <p className="text-xs text-muted-foreground">{s.reason}</p>
            {details?.(s)}
          </div>
        ))}
      </PagedItems>
    </section>
  );
}

function ClosingBook({ row, flow, financing }: { financing: boolean; row: Day; flow?: number | null }) {
  const [open, setOpen] = useState(false);
  if (!row.basis && !row.positions) return null;
  const amount = (v?: number | null) => v == null ? "—" : money(v);
  return (
    <details onToggle={event => setOpen(event.currentTarget.open)}>
      <summary className="cursor-pointer font-medium">
        收盘账本{row.positions && (row.positions.length ? " · 持仓 " + row.positions.length + " 只" : " · 空仓")}
      </summary>
      {open && <div className="mt-3 grid min-w-0 gap-3 tabular-nums">
        <FactGrid columns={4} facts={[
          { label: "现金余额（元）", value: amount(row.basis?.balance) },
          { label: "可用资金（元）", value: amount(row.basis?.cash ?? row.cash) },
          ...(financing ? [{ label: "负债（元）", value: amount(row.basis?.debt ?? row.debt) }] : []),
          { label: "累计净入金（元）", value: amount(flow) },
        ]} />
        {!!row.positions?.length && <PagedItems items={row.positions} size={6} label="收盘持仓">
          {items => items.map((p, i) => <InlineGroup key={p.symbol + i} className="border-t pt-2">
            {instrumentLink(p.symbol, p.name)}
            <strong>{p.qty} {p.symbol.startsWith("5") ? "份" : "股"}</strong>
            <span>成本 {p.cost == null ? "—" : p.cost.toFixed(4)} 元</span>
            <span>收盘价 {p.close == null ? "—" : p.close.toFixed(3)} 元</span>
          </InlineGroup>)}
        </PagedItems>}
      </div>}
    </details>
  );
}

type JournalSelection = { scope: string; choice: string; onlyChanges: boolean };

export function SignalJournal({ run, write, syncing, quick, manual, trades, correct, selection, onSelect }: {
  selection: JournalSelection;
  onSelect: (selection: JournalSelection) => void;
  run: Run;
  write: boolean;
  syncing: boolean;
  quick: (plans: Signal[], label: string) => ReactNode;
  manual: (day: string) => ReactNode;
  trades: Trade[];
  correct: (trade: Trade) => ReactNode;
}) {
  const financing = usesFinancing(run);
  const { choice, onlyChanges } = selection;
  const scope = selection.scope === "recent" && !run.signal_replay ? "all" : selection.scope;
  const setScope = (scope: string) => onSelect({ scope, choice: "", onlyChanges: false });
  const setChoice = (choice: string) => onSelect({ ...selection, choice });
  const performance = useMemo(() => new Map(performanceRows(
    run.days.filter(d => Number.isFinite(d.equity)), run.capital, run.opening_flow,
  ).map(d => [d.day, d])), [run.days, run.capital, run.opening_flow]);
  const gaps = useMemo(() => executionGaps(run), [run]);
  const replay = run.signal_replay;
  const tradeDates = new Set(trades.map(t => t.day));
  const sameRun = (day: Day) => !day.historical && (!day.account_id || day.account_id === run.account_id) &&
    (!day.strategy || day.strategy === run.strategy);
  const days = run.days.filter(d => {
    if (scope === "recent") return replay && sameRun(d) && replay.start <= d.day && d.day <= replay.end;
    if (scope === "gaps") return sameRun(d) && gaps.has(d.day);
    if (scope === "trades") return sameRun(d) && tradeDates.has(d.day);
    if (scope === "signals") return daySignals(d).length;
    if (scope !== "changed") return true;
    const before = comparison(d);
    if (!before) return false;
    const diff = differences(before, daySignals(d));
    return diff.before.length || diff.after.length;
  });
  if (!run.days.length) return <EmptyState title="尚无收盘记录">首次计算后可逐日查看信号。已有成交可在账户与记账中补录。</EmptyState>;
  const filters = (
    <InlineGroup role="group" aria-label="筛选交易日" className="gap-1 max-sm:justify-between max-sm:[&>button]:px-1">
      {[["all", "全部"], ["signals", "有信号"], ["trades", "有成交"], ["gaps", "执行差异"], ["changed", "有变化"], ...(replay ? [["recent", "最近重算"]] : [])].map(([id, label]) =>
        <Button key={id} size="sm" variant={scope === id ? "secondary" : "ghost"} className="px-2 aria-pressed:text-primary"
          aria-pressed={scope === id} onClick={() => setScope(id)}>{label}</Button>
      )}
    </InlineGroup>
  );
  if (!days.length) return (
    <CardContent layout="stack" className="px-0 pt-0">
      {filters}
      <EmptyState title="没有符合条件的交易日" action={<Button variant="outline" onClick={() => setScope("all")}>查看全部日期</Button>} />
    </CardContent>
  );
  const selected = days.findIndex(d => d.day === choice);
  const index = selected < 0 ? days.length - 1 : selected;
  const row = days[index];
  const result = performance.get(row.day);
  const before = comparison(row);
  const plans = daySignals(row);
  const manualPlan = row.execution && !row.issued;
  const diff = before && differences(before, plans);
  const changed = diff && (diff.before.length > 0 || diff.after.length > 0);
  const due = row.signal_due ?? plans[0]?.due ?? run.days[run.days.indexOf(row) + 1]?.day ?? run.due;
  const same = sameRun(row);
  const canEdit = same && write && run.active && run.actual;
  const past = due && Date.now() >= planOpensAt(due);
  const pending = canEdit && past ? plans.filter(s => s.due === due && filledQuantity(s,canEdit) < s.qty) : [];
  const differencesToday = same ? gaps.get(row.day) ?? [] : [];
  const receipts = same ? trades.filter(t => t.day === row.day) : [];
  return (
    <CardContent layout="stack" className="px-0 pt-0">
      {syncing && !signalStatus(run) && <p role="status" className="text-sm text-muted-foreground">正在核对账本并更新信号，当前显示上次记录。</p>}
      {!syncing && !run.error && run.signal_replay && <p role="status" className="text-sm text-muted-foreground">
        {formatChinaDateTime(run.signal_replay.recorded)} 重算覆盖 {run.signal_replay.start} 至 {run.signal_replay.end}，共 {run.signal_replay.count} 个交易日。
      </p>}
      {filters}
      <FieldGroup layout="toolbar" className="items-end">
        <DatePickerField
          label={`信号收盘日 · 第 ${index + 1} / ${days.length} 个交易日`}
          fieldClassName="min-w-0 flex-1 basis-48 sm:max-w-xs"
          value={row.day}
          onChange={setChoice}
          availableDates={days.map(d => d.day)}
          dayNotes={new Map(days.map(d => {
            const count = daySignals(d).length;
            return [d.day, count ? count + " 笔" : ""];
          }))}
        />
        <InlineGroup className="gap-1 max-sm:w-full max-sm:[&>button]:grow max-sm:[&>button]:px-2">
          <Button variant="outline" disabled={!index} onClick={() => setChoice(days[index - 1].day)}>
            <ChevronLeft aria-hidden />{scope === "all" ? "上一交易日" : "上一个"}
          </Button>
          <Button variant="outline" disabled={index === days.length - 1} onClick={() => setChoice(days[index + 1].day)}>
            {scope === "all" ? "下一交易日" : "下一个"}<ChevronRight aria-hidden />
          </Button>
          <Button variant="ghost" disabled={index === days.length - 1 && !choice} onClick={() => setChoice("")}>最新</Button>
        </InlineGroup>
      </FieldGroup>
      <div key={row.day} className="grid min-w-0 gap-4 text-sm">
        <InlineGroup justify="between">
          <strong aria-live="polite">{row.strategy ?? run.strategy} · {row.day} 收盘{due && " → " + due + " 开盘"}</strong>
          {row.recorded && <span className="text-xs text-muted-foreground">更新于 {formatChinaDateTime(row.recorded)}</span>}
        </InlineGroup>
        <FactGrid columns={4} className="rounded-lg bg-muted/50 px-3 py-3" facts={[
          { label: "收盘权益（元）", value: row.equity == null ? "—" : money(row.equity) },
          { label: "当日盈亏（元）", value: profitAmount(result?.change) },
          { label: "累计盈亏（元）", value: profitAmount(result?.profit) },
          { label: "已确认成交", value: same ? receipts.length + " 笔" : "—" },
        ]} />
        <ClosingBook financing={financing} row={row} flow={result?.flow} />
        {differencesToday.length > 0 && (
          <section aria-label="执行差异" className="grid gap-2 border-y py-3">
            <strong>{row.day} 执行差异 · {differencesToday.length} 笔</strong>
            <p className="text-xs text-muted-foreground">按当日有效计划和已确认成交核对。仅补录真实成交，未成交部分以新计划为准。</p>
            <PagedItems key={row.day} label="执行差异" items={differencesToday} size={5}>
              {items => items.map(({ key, plan, qty, fills, diff }) => {
                const order = plan ?? fills[0];
                const unit = order.symbol.startsWith("5") ? "份" : "股";
                const next = plans.filter(s => s.symbol.split(".")[0] === order.symbol.split(".")[0] && s.side === order.side);
                return <InlineGroup key={key} className="text-sm tabular-nums">
                  <Badge variant="outline">{!plan ? "计划外" : !qty ? "未见成交" : diff < 0 ? "部分成交" : "超出计划"}</Badge>
                  {instrumentLink(order.symbol, order.name)}
                  <span>{!financing ? order.side : orderLabel(order)} · 已录 {qty}{plan ? " / 计划 " + plan.qty : ""} {unit}</span>
                  <span className="text-xs text-muted-foreground">
                    {next.length ? "下期同向计划合计 " + next.reduce((sum, s) => sum + s.qty, 0) + " " + unit : "下期无同向计划"}
                  </span>
                  {canEdit && !syncing && plan && diff < 0 && quick([plan], "补录" + orderLabel(plan))}
                </InlineGroup>;
              })}
            </PagedItems>
          </section>
        )}
        <PlanReason showFinancing={financing} reason={row.reason} />
        {(row.issued_at || row.backfilled || row.recalculated || row.issued) && (
          <p className="text-muted-foreground">
            {row.backfilled ? "当日未生成计划，仅展示补算结果。" : row.recalculated || row.issued ? "旧计划仅供对照，重算不会改动真实成交。" : ""}
            {row.issued_at && !row.backfilled && "原计划记录于 " + formatChinaDateTime(row.issued_at) + "。"}
          </p>
        )}
        {diff && <InlineGroup justify="between" className="rounded-lg bg-accent px-3 py-2">
          <span className="inline-flex items-center gap-2 font-medium">
            <GitCompareArrows aria-hidden className="size-4 text-primary" />
            {changed ? "计划有变化" : "两份计划的委托一致"}
          </span>
          {changed && <Button size="sm" variant="outline" aria-pressed={onlyChanges}
            onClick={() => onSelect({ ...selection, onlyChanges: !onlyChanges })}>{onlyChanges ? "查看全部委托" : "仅看差异"}</Button>}
        </InlineGroup>}
        {onlyChanges && changed && <p className="text-xs text-muted-foreground">仅列出差异委托，标题为各自的总笔数。请按更新后的完整计划核对成交。</p>}
        <div className="grid min-w-0 gap-3 lg:grid-cols-[repeat(auto-fit,minmax(min(100%,22rem),1fr))]">
          <Plan details={same ? s => (
            <SignalFills context="journal" signal={s} trades={trades}
              correct={canEdit && !canEdit.pending_id ? correct : undefined}
              record={canEdit && !syncing && pending.includes(s) &&
                quick([s], fillAction(s.due, run.days.at(-1)?.day) + orderLabel(s))} />
          ) : undefined} primary={Boolean(changed)} labels={diff?.labels} title={row.backfilled ? "补算信号" : manualPlan ? "调整后计划" : row.issued || row.recalculated ? "重算信号" : "收盘信号"} signals={plans} changed={diff?.after} filtered={Boolean(onlyChanges && changed)} />
          {before && changed && diff && (
            <Plan labels={diff.labels} title={manualPlan ? "策略原信号" : row.issued ? "当时计划" : "重算前计划"} signals={before} changed={diff.before} filtered={onlyChanges} />
          )}

        </div>
        {due && pending.length > 0 && <InlineGroup>{quick(pending, "按 " + due + " 开盘计划" + fillAction(due, run.days.at(-1)?.day))}</InlineGroup>}
        <div className="grid gap-2 border-t pt-3">
          <strong>{row.day} 已确认成交 · {receipts.length ? receipts.length + " 笔" : same ? "暂无记录" : "已切换账户或策略"}</strong>
          {receipts.length > 0 && <PagedItems items={receipts} label="当日已确认成交" size={6}>
            {items => items.map((t,i) => <InlineGroup key={i}>
              {!financing ? t.side : t.funding ?? t.side} {instrumentLink(t.symbol,t.name)} {t.qty} {t.symbol.startsWith("5")?"份":"股"} × {t.price} 元 · 费用 {money(t.fee)} 元
              {canEdit && t.trade_ref && correct(t)}
            </InlineGroup>)}
          </PagedItems>}
          {canEdit && <InlineGroup>
            {manual(row.day)}
            <p className="text-xs text-muted-foreground">
              {run.paused ? "恢复跟踪后自动更新后续账本、收益和信号。" : "确认入账后，系统会自动重算受影响的账本、收益和信号。"}
            </p>
          </InlineGroup>}
        </div>
      </div>
    </CardContent>
  );
}
