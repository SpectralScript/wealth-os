import { useStockLabel } from "@/features/market/stock-label";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints, reportNumber } from "@/features/metrics/metric-history-data";
import type { PerformanceRead } from "@/lib/api/portfolio-performance";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });

export function PerformanceResult({ report }: { report: PerformanceRead }) {
  const stockLabel = useStockLabel();
  const { result, facts, benchmark, query, instrument_labels: labels } = report;
  const account = new URLSearchParams({ portfolio: query.portfolio_id, account: query.account_id });
  const source: HistoryDataset = {
    name: "固定区间绩效", description: `本次结果引用的估值和已确认账单 · ${result.base_currency}`,
    points: [
      ...metricPoints([
        { at: report.start_at, equity: result.start_equity, phase: "期初估值" },
        { at: report.end_at, equity: result.end_equity, phase: "期末估值" },
      ], (row) => todayChinaIsoDate(new Date(row.at)), (row) => ({ equity: reportNumber(row.equity) }), (row) => row.phase),
      ...metricPoints([benchmark.start, benchmark.end], (row) => row.trade_date,
        (row) => ({ benchmark: reportNumber(row.close) }), (row) => row.symbol),
      ...metricPoints(facts.cash_flows, (row) => todayChinaIsoDate(new Date(row.occurred_at)),
        (row) => ({ cash: reportNumber(row.amount) }),
        (row) => `${row.cash_flow_type === "deposit" ? "入金" : "出金"} · 账单第 ${row.row_number} 行`),
      ...metricPoints(facts.trades, (row) => todayChinaIsoDate(new Date(row.traded_at)), (row) => ({
        commission: reportNumber(row.commission), tradingTax: reportNumber(row.tax), otherFee: reportNumber(row.other_fee),
      }), (row) => `${stockLabel(row.symbol)} · 账单第 ${row.row_number} 行`),
      ...metricPoints(facts.dividends, (row) => row.recorded_on, (row) => ({
        dividend: reportNumber(row.actual_gross_cash), dividendTax: reportNumber(row.actual_tax),
      }), (row) => `${stockLabel(row.symbol)} · 账单第 ${row.row_number} 行`),
    ],
  };
  const view = (key: string, label: string, value: string, chart: HistoryMetric["chart"] = "points",
    comparison?: HistoryMetric) =>
    <MetricHistoryButton subject={{ ...source, points: source.points.filter((row) =>
      row.values[key] != null || (comparison && row.values[comparison.key] != null)) }}
      metric={{ key, label, unit: key === "benchmark" ? "index" : "number", chart }}
      comparison={comparison}>{value}</MetricHistoryButton>;
  return <Card id="portfolio-period-result">
    <CardHeading level={2} title="固定区间结果"
      description={<>{formatChinaDateTime(report.start_at)} 至 {formatChinaDateTime(report.end_at)}</>} />
    <CardContent layout="stack" spacing="roomy">
      <FactGrid columns={3} className="gap-3">
        <Fact label="组合收益 · 修正迪茨" value={view("equity", "组合收益的期初与期末估值", percent.format(Number(result.portfolio_return)), "points", { key: "cash", label: "区间外部资金流水", unit: "number" })} />
        <Fact label="基准价格收益" value={view("benchmark", "基准期初与期末点位", percent.format(Number(result.benchmark_price_return)))} />
        <Fact label="相对基准差值" value={view("equity", "相对收益的期初与期末估值", percent.format(Number(result.excess_return)).replace("%", " 个百分点"), "points", { key: "benchmark", label: "基准期初与期末点位", unit: "index" })} />
      </FactGrid>
      <p className="text-sm text-muted-foreground">外部资金流按实际发生时点加权。基准比较采用指数收盘点位。</p>
      <Separator />
      <section aria-label="金额归因" className="flex flex-col gap-3">
        <h3 className="font-medium">金额归因 · {result.base_currency}</h3>
        <FactGrid columns={3} className="gap-3">
          <Fact label="净损益" value={result.net_pnl} />
          <Fact label="外部资金净流入" value={view("cash", "区间外部资金流水", result.net_external_flow)} />
          <Fact label="股息毛额" value={view("dividend", "逐笔股息毛额", result.gross_dividend)} />
          <Fact label="股息预扣税" value={view("dividendTax", "逐笔股息预扣税", result.dividend_tax)} />
          <Fact label="成交佣金" value={view("commission", "逐笔成交佣金", result.trading_commission)} />
          <Fact label="成交税" value={view("tradingTax", "逐笔成交税", result.trading_tax)} />
          {result.cash_adjustment && <Fact label="现金对账差额" value={result.cash_adjustment} />}
          <Fact label="其他交易费用" value={view("otherFee", "逐笔其他交易费用", result.other_trading_fee)} />
        </FactGrid>
        <FactGrid aria-label="逐证券价格与成交损益" columns={2} className="gap-3">
          {Object.entries(result.market_and_trade_pnl).map(([id, amount]) =>
            <Fact key={id} label={`${labels[id] ?? id} 价格与成交损益`} value={amount} />)}
        </FactGrid>
      </section>
      <Separator />
      <section aria-label="外部资金流明细" className="flex flex-col gap-3">
        <h3 className="font-medium">外部资金流</h3>
        {facts.cash_flows.length ? <ul className="flex flex-col gap-2 text-sm">
          {facts.cash_flows.map((flow) => <li key={flow.source_row_hash}>
            {flow.cash_flow_type === "deposit" ? "入金" : "出金"} · {flow.amount} {result.base_currency} · {formatChinaDateTime(flow.occurred_at)}
          </li>)}
        </ul> : <p className="text-sm text-muted-foreground">期间无外部入金或出金。</p>}
      </section>
      <Separator />
      <FactGrid columns={2} className="gap-3" aria-label="固定来源">
        <Fact label="基准代码" value={benchmark.start.symbol} />
        <Fact label="基准期初与期末点位" value={`${benchmark.start.close} → ${benchmark.end.close}`} />
        <Fact label="基准期初点位可得时间" value={formatChinaDateTime(benchmark.start.known_at)} />
        <Fact label="基准期末点位可得时间" value={formatChinaDateTime(benchmark.end.known_at)} />
        <Fact label="基准版本" value={benchmark.version_id} />
        <Fact label="绩效结果摘要" value={result.performance_hash} />
      </FactGrid>
      <InlineGroup align="stretch">
        <Button asChild variant="outline" size="sm"><Link href={`/portfolio/performance?${account}&valuation=${encodeURIComponent(query.start_valuation_id)}`}>查看期初估值</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/portfolio/performance?${account}&valuation=${encodeURIComponent(query.end_valuation_id)}`}>查看期末估值</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/decisions/external-facts?${account}&batch=${encodeURIComponent(facts.batch_id)}`}>查看账单与费用</Link></Button>
      </InlineGroup>
    </CardContent>
  </Card>;
}
