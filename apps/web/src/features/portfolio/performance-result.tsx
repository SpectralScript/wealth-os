import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import type { PerformanceRead } from "@/lib/api/portfolio-performance";
import { formatChinaDateTime } from "@/lib/time";

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });

export function PerformanceResult({ report }: { report: PerformanceRead }) {
  const { result, facts, benchmark, query, instrument_labels: labels } = report;
  const account = new URLSearchParams({ portfolio: query.portfolio_id, account: query.account_id });
  return <Card id="portfolio-period-result">
    <CardHeader>
      <CardTitle asChild><h2>固定区间结果</h2></CardTitle>
      <CardDescription>{formatChinaDateTime(report.start_at)} 至 {formatChinaDateTime(report.end_at)}</CardDescription>
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-5">
      <dl className="grid gap-3 sm:grid-cols-3">
        <Fact label="组合收益 · 修正迪茨" value={percent.format(Number(result.portfolio_return))} />
        <Fact label="基准价格收益" value={percent.format(Number(result.benchmark_price_return))} />
        <Fact label="相对基准差值" value={percent.format(Number(result.excess_return)).replace("%", " 个百分点")} />
      </dl>
      <p className="text-sm text-muted-foreground">外部资金流按实际发生时点加权。基准比较采用指数收盘点位。</p>
      <Separator />
      <section aria-label="金额归因" className="flex flex-col gap-3">
        <h3 className="font-medium">金额归因 · {result.base_currency}</h3>
        <dl className="grid gap-3 sm:grid-cols-3">
          <Fact label="净损益" value={result.net_pnl} />
          <Fact label="外部资金净流入" value={result.net_external_flow} />
          <Fact label="股息毛额" value={result.gross_dividend} />
          <Fact label="股息预扣税" value={result.dividend_tax} />
          <Fact label="成交佣金" value={result.trading_commission} />
          <Fact label="成交税" value={result.trading_tax} />
          <Fact label="其他交易费用" value={result.other_trading_fee} />
        </dl>
        <dl aria-label="逐证券价格与成交损益" className="grid gap-3 sm:grid-cols-2">
          {Object.entries(result.market_and_trade_pnl).map(([id, amount]) =>
            <Fact key={id} label={`${labels[id] ?? id} 价格与成交损益`} value={amount} />)}
        </dl>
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
      <dl className="grid gap-3 sm:grid-cols-2" aria-label="固定来源">
        <Fact label="基准代码" value={benchmark.start.symbol} />
        <Fact label="基准期初与期末点位" value={`${benchmark.start.close} → ${benchmark.end.close}`} />
        <Fact label="基准期初点位可得时间" value={formatChinaDateTime(benchmark.start.known_at)} />
        <Fact label="基准期末点位可得时间" value={formatChinaDateTime(benchmark.end.known_at)} />
        <Fact label="基准版本" value={benchmark.version_id} />
        <Fact label="绩效结果摘要" value={result.performance_hash} />
      </dl>
      <div className="flex flex-wrap gap-2">
        <Button asChild variant="outline" size="sm"><Link href={`/portfolio/performance?${account}&valuation=${encodeURIComponent(query.start_valuation_id)}`}>查看期初估值</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/portfolio/performance?${account}&valuation=${encodeURIComponent(query.end_valuation_id)}`}>查看期末估值</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/decisions/reconciliation?${account}&batch=${encodeURIComponent(facts.batch_id)}`}>查看账单与费用</Link></Button>
      </div>
    </CardContent>
  </Card>;
}

function Fact({ label, value }: { label: string; value: string }) {
  return <div className="min-w-0 text-sm">
    <dt className="text-muted-foreground">{label}</dt>
    <dd className="break-all font-medium tabular-nums">{value}</dd>
  </div>;
}
