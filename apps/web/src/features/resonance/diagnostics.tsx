import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { ReturnCalendar } from "@/features/metrics/return-calendar";
import type { Ledger } from "./replay-ledger";
import { compare, money, pct, signed, usesFinancing } from "./model";

type Analysis = Pick<Ledger, "strategy" | "days" | "capital" | "interest" | "fills">;
export function diagnose(run: Analysis) {
  const series = run.days.map((d) => [d.day, d.equity, true] as [string, number, boolean]);
  const [m] = compare([{ ...run, id: run.strategy, series }], false);
  const monthly = new Map<string, number>();
  let previous = run.capital,
    streak = 0,
    longest = 0,
    best = -Infinity,
    worst = Infinity,
    low = "",
    exposed = 0,
    concentration = 0,
    invested = 0;
  for (const [i, d] of run.days.entries()) {
    const daily = d.equity / previous - 1;
    best = Math.max(best, daily);
    worst = Math.min(worst, daily);
    for (const key of [d.day.slice(0, 7), d.day.slice(0, 4)])
      monthly.set(key, (monthly.get(key) ?? 1) * (1 + daily));
    previous = d.equity;
    if (m.underwater[i][1] < 0) {
      streak++;
      longest = Math.max(streak, longest);
      if (!low && m.underwater[i][1] === -m.drawdown) low = d.day;
    } else streak = 0;
    if (d.positions?.length) invested++;
    for (const p of d.positions ?? []) {
      const w = (p.qty * p.close) / d.equity;
      exposed += w;
      concentration = Math.max(concentration, w);
    }
  }
  const closed = run.fills.flatMap((f) => (f.profit == null ? [] : [f.profit]));
  const winners = closed.filter((p) => p > 0),
    losers = closed.filter((p) => p < 0);
  const total = (v: number[]) => v.reduce((a, b) => a + b, 0);
  const ratio =
    winners.length && losers.length
      ? total(winners) / winners.length / (-total(losers) / losers.length)
      : null;
  return { m, monthly, best, worst, longest, low, invested, exposed, concentration, closed, winners, ratio };
}

export function Diagnostics({ run }: { run: Analysis }) {
  if (!run.days.length) return null;
  const { m, monthly, best, worst, longest, low, invested, exposed, concentration, closed, winners, ratio } =
    diagnose(run);
  const detailed = run.days.every((d) => d.positions != null);
  const financing = usesFinancing(run);
  const metrics = [
    ["年化收益", m.annual === null ? "—" : signed(m.annual)],
    ["年化波动", m.volatility === null ? "—" : pct(m.volatility)],
    ["夏普率", m.sharpe?.toFixed(3) ?? "—"],
    ["卡玛比率", m.annual !== null && m.drawdown > 0 ? (m.annual / m.drawdown).toFixed(2) : "—"],
    ["最佳单日", signed(best)],
    ["最差单日", signed(worst)],
    ["最大回撤谷底", low || "—"],
    ["最长回撤期", longest + " 日"],
    ["持仓日占比", detailed ? pct(invested / run.days.length) : "—"],
    ["平均仓位", detailed ? pct(exposed / run.days.length) : "—"],
    ["单股峰值仓位", detailed ? pct(concentration) : "—"],
    ["平均盈亏比", ratio?.toFixed(2) ?? "—"],
    ["已平仓笔数", closed.length || detailed ? String(closed.length) : "—"],
    ["个股胜率", closed.length ? pct(winners.length / closed.length) : "—"],
    ["交易费（元）", money(run.fills.reduce((a, f) => a + f.fee, 0))],
    ...(financing ? [["融资利息（元）", run.interest == null ? "—" : money(run.interest)]] : []),
  ];
  return (
    <Card density="flush">
      <CardHeading
        title="风险与交易分析"
        description={
          <>
            {run.days[0].day} 至 {run.days.at(-1)?.day} · {run.days.length} 个交易日 · {run.strategy}
          </>
        }
      />
      <CardContent className="grid gap-4 px-0">
        <dl className="grid grid-cols-2 gap-px bg-border/60 sm:grid-cols-4">
          {metrics.map(([k, v]) => (
            <div key={k} className="grid gap-1 bg-card px-4 py-3">
              <dt className="text-xs text-muted-foreground">{k}</dt>
              <dd className="text-base font-semibold tabular-nums">{v}</dd>
            </div>
          ))}
        </dl>
        <h3 className="px-4 text-sm font-semibold">月度收益</h3>
        <ReturnCalendar returns={new Map(Array.from(monthly, ([key, growth]) => [key, growth - 1]))} />
        <p className="px-4 pb-4 text-xs leading-5 text-muted-foreground">
          首尾年、月仅统计区间内复合收益。{run.strategy.startsWith("DDR-")
            ? "年化收益按每年 252 个交易日复合计算，短区间外推波动较大。"
            : "年化收益按自然日计算，不足 30 天留空。"}卡玛比率为年化收益除以最大回撤。仓位以日终市值除以权益，平均含空仓日。盈亏比按平均盈利与平均亏损绝对值计算{financing && "，不分摊融资利息"}。
        </p>
      </CardContent>
    </Card>
  );
}
