import { orderKey, orderLabel, daySignals, type RecordedTrade, type Run, type Signal } from "./model";
import type { Trade } from "./replay-ledger";

export function isRunDay(run: Run, row: Run["days"][number]) {
  return Boolean(row.account_id && row.account_id === run.account_id && !row.historical &&
    (!row.strategy || row.strategy === run.strategy));
}

function tradeBook(run: Run) {
  if (!run.active) return run.archived_trades;
  const actual = run.actual;
  const day = actual?.trade_day ?? actual?.as_of;
  const book = actual?.trades_by_day;
  return day && actual?.trades?.length && !book?.[day] ? { ...book, [day]: actual.trades } : book;
}

export function liveTrades(run: Run): Trade[] {
  const book = tradeBook(run);
  // 账本没有逐单关联键。同日同方向只有一份计划时才提供对照，分笔成交仍各自保留。
  const references = new Map<string, Signal | null>();
  for (const day of run.days) {
    if (!isRunDay(run, day)) continue;
    for (const signal of daySignals(day)) {
      const id = signal.due + "/" + orderKey(signal);
      references.set(id, references.has(id) ? null : signal);
    }
  }
  return Object.entries(book ?? {})
    .sort(([a], [b]) => b.localeCompare(a))
    .flatMap(([day, entries]) =>
      entries.map((entry) => {
        const plan = references.get(day + "/" + orderKey(entry));
        return {
          ...entry,
          funding: entry.side === "买入" && entry.financing_amount != null ? orderLabel(entry) : undefined,
          day,
          status: entry.corrected ? "已更正" : "已确认",
          signal: plan?.day,
          planned: plan?.qty,
          guard: plan?.limit,
          close: plan?.close,
          reason: plan?.reason,
        };
      }),
    );
}

export function reconcileOrders(plans: Signal[], trades: RecordedTrade[]) {
  const keys = new Set([...plans, ...trades].map(orderKey));
  return Array.from(keys, key => {
    const plan = plans.find(s => orderKey(s) === key);
    const fills = trades.filter(t => orderKey(t) === key);
    const qty = fills.reduce((sum, t) => sum + t.qty, 0);
    return { key, plan, fills, qty, diff: qty - (plan?.qty ?? 0) };
  });
}

// 按应成交日核对，收盘生成的下一期计划只供对照，不抵扣当日差额。
export function executionGaps(run: Run) {
  const book = tradeBook(run);
  const result = new Map<string, ReturnType<typeof reconcileOrders>>();
  if (!book) return result;
  const reports = new Set(run.actual?.report_days);
  for (const row of run.days) {
    if (!isRunDay(run, row)) continue;
    const plans = daySignals(row);
    const due = row.signal_due ?? plans[0]?.due;
    if (!due || (!book[due]?.length && !reports.has(due))) continue;
    const gaps = reconcileOrders(plans.filter(s => s.due === due), book[due] ?? []).filter(s => s.diff);
    if (gaps.length) result.set(due, gaps);
  }
  return result;
}
