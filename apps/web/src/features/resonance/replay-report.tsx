import { Download, StepForward } from "lucide-react";
import { useState, type Ref } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/feedback-state";
import { FactGrid } from "@/components/ui/fact-grid";
import { SummaryTable } from "@/components/ui/summary-table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { instrumentLink } from "@/features/market/instrument-link";
import { useSecurityLabel } from "@/features/market/stock-label";
import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import { money, pct, signed, usesFinancing } from "./model";
import { AccountPerformance } from "./account-performance";
import { Diagnostics } from "./diagnostics";
import { SessionReview } from "./session-review";
import { TradeRecords, executed } from "./trade-records";
import type { Ledger } from "./replay-ledger";

const amount = (v?: number | null) => (v == null ? "—" : money(v));

export function ReplayReport({
  resultRef,
  ledger,
  title,
  parameters,
}: {
  resultRef?: Ref<HTMLDivElement>;
  ledger: Ledger;
  title: string;
  parameters: Record<string, string>;
}) {
  const [view, setView] = useState("performance");
  const [day, setDay] = useState("");
  const label = useSecurityLabel();
  const { days, fills, capital, positions, benchmark, original } = ledger;
  const financing = usesFinancing(ledger);
  const last = days.at(-1);
  if (!last) return <EmptyState title="区间内没有交易日">请调整起始日期或结束日期。</EmptyState>;
  const start = days[0].day,
    end = last.day;
  const index = benchmark?.at(-1)?.[1];
  const originalEnd = original?.at(-1);
  const gain = last.equity / capital - 1;
  const filled = fills.filter(executed);
  let peak = capital,
    drawdown = 0;
  for (const row of days) {
    peak = Math.max(peak, row.equity);
    drawdown = Math.max(drawdown, 1 - row.equity / peak);
  }
  function review(value: string) {
    setDay(value);
    setView("session");
  }
  function download() {
    const named = <T extends { symbol: string; name?: string | null }>(t: T) => {
      const name = label(t.symbol, t.name, "CN", "name");
      return { ...t, name: name === "名称待核对" ? null : name };
    };
    const body = {
      purpose: "历史回放，不可下单或入账",
      parameters,
      ...ledger,
      days: days.map((d) => ({ ...d, signals: d.signals.map(named), positions: d.positions?.map(named) })),
      orders: fills.map(named),
      fills: undefined,
      positions: positions?.map(named),
      source: ledger.source,
    };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(body)], { type: "application/json" }));
    a.download = [ledger.strategy, start, end, "回放.json"].join("-");
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  return (
    <Card ref={resultRef} tabIndex={-1} className="scroll-mt-20" aria-label="回放结果">
      <CardHeading
        level={2}
        title={"历史回放 · " + title}
        description={
          start + " 至 " + end + " · " + days.length + " 个交易日 · 期初权益 " + money(capital) + " 元"
        }
        actions={
          <>
            <Button size="sm" variant="outline" onClick={download}>
              <Download aria-hidden />导出历史账本
            </Button>
            <Button size="sm" variant="outline" onClick={() => review(start)}>
              <StepForward aria-hidden />从起点逐日复盘
            </Button>
          </>
        }
      />
      <CardContent layout="stack">
        <FactGrid
          aria-label="回放概览"
          columns={4}
          className="rounded-lg bg-muted/60 p-4 [&_dd]:text-base [&_dd]:font-semibold sm:[&_dd]:text-xl"
          facts={[
            { label: "回放收益", value: <span className={gain > 0 ? "text-market-rise" : gain < 0 ? "text-market-fall" : undefined}>{signed(gain)}</span> },
            { label: "累计盈亏（元）", value: money(last.equity - capital) },
            { label: "期末权益（元）", value: money(last.equity) },
            { label: "最大回撤", value: pct(drawdown) },
          ]}
        />
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-sm tabular-nums">
          <span>委托 {fills.length} 笔</span>
          <span>成交 {filled.length} 笔</span>
          <span className={fills.length > filled.length ? "text-warning" : undefined}>未成交 {fills.length - filled.length} 笔</span>
          <span>交易费用 {money(fills.reduce((a, f) => a + f.fee, 0))} 元</span>
          <Dialog>
            <DialogTrigger asChild>
              <Button variant="link" size="sm" className="h-auto p-0 sm:ml-auto">回放口径与成本</Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>回放口径与成本</DialogTitle>
                <DialogDescription>{title} · {start} 至 {end}</DialogDescription>
              </DialogHeader>
              <p className="text-sm leading-relaxed">{ledger.note} {ledger.costs != null && <>累计费用 {money(ledger.costs)} 元。</>}
                {ledger.rounds != null && <>完成 {ledger.rounds} 轮。</>}
                {ledger.version && <>版本 {ledger.version.slice(0, 12)}。</>}历史结果不代表实盘成交。
              </p>
            </DialogContent>
          </Dialog>
        </div>
        <Tabs value={view} onValueChange={setView}>
          <TabsList level={2} aria-label="运行明细">
            <TabsTrigger value="performance">收益对照</TabsTrigger>
            <TabsTrigger value="account">账户走势</TabsTrigger>
            <TabsTrigger value="orders">逐笔委托 · {fills.length}</TabsTrigger>
            <TabsTrigger value="positions">持仓跟踪</TabsTrigger>
            <TabsTrigger value="days">每日记录 · {days.length}</TabsTrigger>
            <TabsTrigger value="session">逐日复盘</TabsTrigger>
            <TabsTrigger value="risk">风险与交易</TabsTrigger>
          </TabsList>
          <TabsContent value="performance">
            {days.length > 1 ? (
              <MetricSeriesChart
                compact
                fullRange
                tradingSessions
                label="区间回放净值与基准"
                range={{ start, end }}
                onDateClick={review}
                plots={[
                  {
                    id: "replay",
                    name: ledger.strategy + " 回放",
                    points: days.map((d) => [d.day, d.equity / capital] as [string, number]),
                  },
                  ...(original?.length ? [{ id: "original", name: "冻结研究基准", points: original }] : []),
                  ...(benchmark?.length ? [{ id: "sse", name: "上证指数", points: benchmark }] : []),
                ].map((p) => ({ ...p, unit: "number", unitLabel: "净值", chart: "line" }))}
              />
            ) : (
              <p>该区间仅有一个交易日，可查看逐日复盘。</p>
            )}
            {!benchmark && (
              <p className="text-xs text-muted-foreground">该账本未提供同期基准，仅显示回放净值。</p>
            )}
            <FactGrid
              columns={3}
              facts={[
                ...(benchmark?.length
                  ? [
                      {
                        label: "冻结研究基准",
                        value: originalEnd?.[0] === end ? signed(originalEnd[1] - 1) : "—",
                      },
                      { label: "上证指数", value: index == null ? "—" : signed(index - 1) },
                      { label: "相对指数超额", value: index == null ? "—" : signed(gain + 1 - index) },
                    ]
                  : [
                      { label: "期末净值", value: (1 + gain).toFixed(4) },
                      { label: "期末现金（元）", value: money(last.cash) },
                      !financing || ledger.strategy.startsWith("DIV-")
                        ? { label: "年化收益（252 日）", value: ledger.annual == null ? "—" : signed(ledger.annual) }
                        : { label: "期末负债（元）", value: money(last.debt) },
                    ]),
              ]}
            />
          </TabsContent>
          <TabsContent value="account">
            <AccountPerformance days={days} capital={capital} />
          </TabsContent>
          <TabsContent value="orders">
            <TradeRecords showFinancing={financing} trades={fills} />
          </TabsContent>
          <TabsContent value="positions">
            <FactGrid
              columns={financing ? 4 : 3}
              facts={[
                { label: "现金（元）", value: amount(last.cash) },
                {
                  label: "股票（元）",
                  value: amount(last.stocks ?? last.positions?.reduce((s, p) => s + p.qty * p.close, 0)),
                },
                { label: "基金（元）", value: amount(last.funds) },
                ...(financing ? [{ label: "融资负债（元）", value: amount(last.debt) }] : []),
              ]}
            />
            {positions?.length ? (
              <SummaryTable
                title="期末持仓"
                headers={[
                  "证券",
                  "买入日",
                  "模块",
                  "股 / 份",
                  "成本（元）",
                  "收盘价（元）",
                  "市值（元）",
                  "浮盈亏（元）",
                  "浮盈亏率",
                  "止损参考（元）",
                  "止盈参考（元）",
                ]}
                numeric={[3, 4, 5, 6, 7, 8, 9, 10]}
                rows={positions.map((p) => [
                  instrumentLink(p.symbol, p.name),
                  p.bought,
                  p.module,
                  p.qty,
                  p.cost == null ? "—" : Number(p.cost.toFixed(4)),
                  p.close,
                  p.close == null ? "—" : money(p.qty * p.close),
                  p.cost && p.close != null ? money(p.qty * (p.close - p.cost)) : "—",
                  p.cost && p.close != null ? signed(p.close / p.cost - 1) : "—",
                  p.cost && ledger.original ? ((p.signal_cost ?? p.cost) * 0.95).toFixed(3) : "—",
                  p.cost && ledger.original ? ((p.signal_cost ?? p.cost) * 1.015).toFixed(3) : "—",
                ])}
              />
            ) : (
              <p>{positions ? "期末空仓" : "期末持股 " + last.count + " 只，未提供逐笔持仓。"}</p>
            )}
          </TabsContent>
          <TabsContent value="days">
            {view === "days" && (
              <SummaryTable
                title="每日记录"
                headers={[
                  "日期",
                  "权益（元）",
                  "当日盈亏（元）",
                  "当日收益",
                  "现金（元）",
                  "股票（元）",
                  "基金（元）",
                  ...(financing ? ["融资负债（元）"] : []),
                  "应收（元）",
                  "持股数",
                  "趋势预算",
                  "受限笔数",
                  ...(financing ? ["累计利息（元）"] : []),
                  "收盘说明",
                ]}
                numeric={Array.from({ length: financing ? 12 : 10 }, (_, i) => i + 1)}
                rows={days
                  .map((r, i) => {
                    const prev = days[i - 1]?.equity ?? capital;
                    return [
                      <Button
                        key={r.day}
                        variant="link"
                        size="sm"
                        aria-label={r.day + " 逐日复盘"}
                        onClick={() => review(r.day)}
                      >
                        {r.day}
                      </Button>,
                      money(r.equity),
                      money(r.equity - prev),
                      signed(r.equity / prev - 1),
                      money(r.cash),
                      amount(r.stocks ?? r.positions?.reduce((s, p) => s + p.close * p.qty, 0)),
                      amount(r.funds),
                      ...(financing ? [money(r.debt)] : []),
                      amount(r.due),
                      r.count ?? r.positions?.length,
                      r.weight == null ? "—" : pct(r.weight),
                      r.deferred,
                      ...(financing ? [amount(r.interest)] : []),
                      r.reason,
                    ];
                  })
                  .reverse()}
              />
            )}
          </TabsContent>
          <TabsContent value="session">
            <SessionReview run={ledger} value={day} select={setDay} />
          </TabsContent>
          <TabsContent value="risk">
            <Diagnostics run={ledger} />
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}
