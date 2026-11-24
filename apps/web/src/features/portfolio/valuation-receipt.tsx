import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import type { ValuationDetails } from "@/lib/api/portfolio-valuations";
import { formatChinaDateTime } from "@/lib/time";

const weight = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

export function ValuationReceipt({ receipt, currentCheckpoint }: { receipt: ValuationDetails; currentCheckpoint?: string }) {
  const { business_input: input, valuation } = receipt;
  const accountQuery = new URLSearchParams({ portfolio: receipt.portfolio_id, account: receipt.account_id });
  const openingQuery = new URLSearchParams(accountQuery);
  openingQuery.set("version", String(input.checkpoint.opening_version));
  const batchQuery = new URLSearchParams(accountQuery);
  if (input.checkpoint.external_import_id) batchQuery.set("batch", input.checkpoint.external_import_id);
  return <Card id="valuation-receipt">
    <CardHeader>
      <div className="flex flex-wrap items-center gap-2">
        <CardTitle asChild><h2>固定估值回执</h2></CardTitle>
        {currentCheckpoint && input.checkpoint.id !== currentCheckpoint && <Badge variant="outline">历史账本版本</Badge>}
      </div>
      <CardDescription>{formatChinaDateTime(receipt.valued_at)} · 当日原始收盘价</CardDescription>
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      <dl className="grid gap-3 sm:grid-cols-3">
        <Fact label="总权益" value={`${valuation.total_equity} CNY`} />
        <Fact label="持仓市值" value={`${valuation.total_market_value} CNY`} />
        <Fact label="账面现金" value={`${valuation.cash} CNY`} />
      </dl>
      <Separator />
      <ul className="flex flex-col gap-3" aria-label="持仓估值">
        {input.price.prices.map((price) => <li key={price.instrument_id}>
          <h3 className="break-words text-sm font-medium">{price.symbol}</h3>
          <dl className="mt-2 grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
            <Fact label="持仓数量" value={valuation.positions[price.instrument_id]} />
            <Fact label="收盘价" value={`${price.close} CNY`} />
            <Fact label="市值与权重" value={`${valuation.market_values[price.instrument_id]} CNY · ${weight.format(Number(valuation.weights[price.instrument_id]))}`} />
            <Fact label="价格可得时间" value={formatChinaDateTime(price.known_at)} />
          </dl>
        </li>)}
      </ul>
      <Separator />
      <dl className="grid gap-3 text-sm sm:grid-cols-2" aria-label="估值来源">
        <Fact label="账本版本" value={input.checkpoint.id} />
        <Fact label="账本确认时间" value={formatChinaDateTime(input.checkpoint.recorded_at)} />
        <Fact label="固定价格版本" value={input.price.version_id} />
        <Fact label="价格查询摘要" value={input.price.query_hash} />
        <Fact label="本币汇率" value={`CNY → CNY · 1 · ${formatChinaDateTime(input.fx.as_of)}`} />
        <Fact label="估值摘要" value={valuation.valuation_hash} />
      </dl>
      <div className="flex flex-wrap gap-2">
        <Button asChild variant="outline" size="sm"><Link href={`/portfolio/accounts?${openingQuery}#opening-history`}>查看期初版本</Link></Button>
        {input.checkpoint.external_import_id && <Button asChild variant="outline" size="sm">
          <Link href={`/decisions/reconciliation?${batchQuery}`}>查看对账回执</Link>
        </Button>}
        <Button asChild variant="outline" size="sm">
          <Link href={`/risk/exposures?${accountQuery}&valuation=${encodeURIComponent(receipt.id)}`}>解释此估值风险</Link>
        </Button>
        <Button asChild variant="outline" size="sm">
          <Link href={`/portfolio/performance?${accountQuery}&valuation=${encodeURIComponent(receipt.id)}`}>估值固定链接</Link>
        </Button>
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
