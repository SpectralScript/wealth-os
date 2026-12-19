import { attachPlans, type Ledger, type ReplayDay, type Trade } from "./replay-ledger";

export const phases = ["1", "2", "3"].map((value) => ({ value, label: "每月第 " + value + " 个调仓周" }));
export type DividendResult = {
  fee_account?: "ordinary" | "credit";
  financing_pct?: number;
  capital: number;
  coverage: { start: string; end: string };
  annual: number | null;
  drawdown: number;
  version: string;
  source?: string;
  daily: [string, number, number, number, number, number, number, number, number?, number?, number?][];
  orders: [
    string,
    string,
    string,
    number,
    number | null,
    number,
    string,
    number?,
    (number | null)?,
    (number | null)?,
    number?,
    (string | null)?,
    ({ funding: string; qty: number }[] | null)?,
  ][];
  positions: [string, number, number, number?, string?][][];
};

export function dividendLedger(result: DividendResult, strategy: string): Ledger {
  const last = result.daily.at(-1);
  const elapsed = last ? (Date.parse(last[0]) - Date.parse(result.daily[0][0])) / 86_400_000 : 0;
  const research = result.financing_pct && last && elapsed >= 365
    ? `本周位按自然日计算的复合年化收益为 ${(((last[1] / result.capital) ** (365.25 / elapsed) - 1) * 100).toFixed(2)}%。`
    : "";
  const days: ReplayDay[] = result.daily.map(
    ([day, equity, stocks, funds, cash, reserve, , count, debt, interest, due], i) => ({
      day,
      equity,
      stocks,
      funds,
      cash: Math.max(0, cash + reserve),
      count,
      debt: debt ?? 0,
      interest,
      due,
      signals: [],
      positions: result.positions[i]?.map(([symbol, qty, close, cost, bought]) => ({
        symbol,
        qty,
        close,
        cost,
        bought,
        module: symbol === "511010.SH" ? "国债" : "红利",
      })),
    }),
  );
  const fills: Trade[] = result.orders.map(
    ([signal, day, symbol, q, price, fee, status, requested = q, guard, profit, close, funding]) => ({
      signal,
      day,
      symbol,
      qty: Math.abs(q),
      planned: Math.abs(requested),
      guard,
      profit,
      close,
      price,
      fee,
      status,
      side: requested > 0 ? "买入" : "卖出",
      funding: requested > 0 && result.financing_pct ? funding ?? "现金买入" : undefined,
      reason: symbol === "511010.SH" ? "股债调配" : "红利调仓",
    }),
  );
  attachPlans(days, fills);
  return {
    strategy,
    version: result.version,
    source: result.source,
    annual: result.annual,
    days,
    fills,
    capital: result.capital,
    positions: days.at(-1)?.positions,
    costs: last?.[6],
    interest: last?.[9],
    note: research + (result.financing_pct ? `仅允许高频入选股融资，上限为净资产的 ${result.financing_pct}%，防御期降至零。按实际借款年息 4% 回测，未限制融资标的。 ` : "") + "首日空仓，按当日收盘时已生效的目标生成计划，下一交易日开盘撮合。全期按" + (result.fee_account === "ordinary" ? "普通账户万 1.154" : "信用账户万 2.854") + "计股票佣金，每笔最低 5 元。过户费万 0.1，卖出印花税万 5。国债 ETF 免佣，不另计滑点。平仓盈亏按含买入费用的移动均价计算，分红另计入权益。",
  };
}
