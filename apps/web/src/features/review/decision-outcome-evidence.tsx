import { useStockLabel } from "@/features/market/stock-label";
import Link from "next/link";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableColumns, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { OpportunityEvidence, outcomeLabel as decisionChoice } from "@/features/decisions/investment-decision-evidence";
import type { OutcomeCreate, OutcomePreview } from "@/lib/api/decision-outcomes";
import { formatChinaDateTime } from "@/lib/time";

export const outcomeLabel: Record<OutcomeCreate["status"], string> = {
  completed: "全部完成", partial: "部分完成", not_executed: "未执行", deviated: "存在偏差",
};
const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });
const amount = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const rate = (value: number | string) => percentage.format(Number(value));

export function DecisionOutcomeEvidence({ record, reversed = [] }: {
  record: OutcomePreview; reversed?: string[];
}) {
  const stockLabel = useStockLabel();
  const { evidence } = record;
  const { trades, actual_valuation: actual, attribution } = evidence;
  const scope = new URLSearchParams({ portfolio: evidence.portfolio_id, account: evidence.account_id });
  return <Card>
    <CardHeading title="决定与核验证据" />
    <CardContent layout="stack">
      <InlineGroup align="stretch">
        <Button asChild variant="outline" size="sm"><Link href={`/decisions/records?${scope}&decision=${evidence.decision.id}#confirmed-decision`}>
          原决定 · {decisionChoice[evidence.decision.outcome]}
        </Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/portfolio/performance?${scope}&valuation=${evidence.decision_valuation_id}`}>决定时估值</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/risk/exposures?${scope}&assessment=${evidence.decision_risk_id}`}>决定时风险</Link></Button>
        {actual && <Button asChild variant="outline" size="sm"><Link href={`/portfolio/performance?${scope}&valuation=${actual.id}`}>执行后估值</Link></Button>}
      </InlineGroup>
      <OpportunityEvidence item={evidence.opportunity} />
      {evidence.decision_retired_at && <p className="text-sm text-muted-foreground">
        原决定处置时间 · {formatChinaDateTime(evidence.decision_retired_at)}
      </p>}
      {trades.length ? <Table>
        <TableColumns columns={["已核对成交", "方向与数量", "成交价", "价格时点与凭据"]} />
        <TableBody>{trades.map((row) => <TableRow key={`${row.posting_id}:${row.row_number}`}>
          <TableCell className="whitespace-normal break-words">{stockLabel(row.trade.symbol)}</TableCell>
          <TableCell>{row.trade.side === "buy" ? "买入" : "卖出"} {amount.format(Number(row.trade.quantity))}</TableCell>
          <TableCell>{amount.format(Number(row.trade.price))}</TableCell>
          <TableCell className="whitespace-normal">
            <InlineGroup align="stretch">
              <span>{formatChinaDateTime(row.trade.traded_at)}</span>
              {reversed.includes(row.posting_id) && <Badge variant="destructive">来源已冲销</Badge>}
            </InlineGroup>
            <Link className="break-words text-sm underline" href={`/decisions/external-facts?${scope}&batch=${row.batch_id}`}>
              {row.source_file_name} · 第 {row.row_number} 行
            </Link>
          </TableCell>
        </TableRow>)}</TableBody>
      </Table> : <p className="text-sm text-muted-foreground">本次未关联成交。</p>}
      {actual && <section aria-label="目标与实际组合权重" className="flex min-w-0 flex-col gap-2">
        <h4 className="font-medium">目标与实际组合权重</h4>
        <Table>
          <TableHeader><TableRow><TableHead scope="col">资产</TableHead><TableHead scope="col" className="text-right">冻结目标</TableHead>
            <TableHead scope="col" className="text-right">执行后估值</TableHead></TableRow></TableHeader>
          <TableBody>{actual.weights.map((row) => <TableRow key={row.instrument_id}>
            <TableCell className="whitespace-normal break-words">{stockLabel(row.symbol)}</TableCell>
            <TableCell className="text-right">{row.target_weight == null ? "—" : rate(row.target_weight)}</TableCell>
            <TableCell className="text-right">{rate(row.actual_weight)}</TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </section>}
      {attribution?.state === "unavailable" && <p role="status" className="text-sm">{attribution.reason}</p>}
      {attribution?.result && <section aria-label="固定区间绩效" className="flex min-w-0 flex-col gap-2">
        <h4 className="font-medium">固定区间绩效与归因</h4>
        <p className="text-sm text-muted-foreground">账户区间口径 · 修正迪茨收益与价格指数</p>
        <FactGrid columns={3} className="gap-3 text-sm">
          <div><dt className="text-muted-foreground">区间收益</dt><dd>{rate(attribution.result.portfolio_return)}</dd></div>
          <div><dt className="text-muted-foreground">价格基准收益</dt><dd>{rate(attribution.result.benchmark_price_return)}</dd></div>
          <div><dt className="text-muted-foreground">区间损益（CNY）</dt><dd>{amount.format(Number(attribution.result.net_pnl))}</dd></div>
        </FactGrid>
        <details className="text-sm">
          <summary className="cursor-pointer">区间金额分项</summary>
          <FactGrid columns={3} className="mt-2 gap-3">
            {Object.entries(attribution.result.market_and_trade_pnl).map(([id, pnl]) => <div key={id}>
              <dt className="break-all">{stockLabel(actual?.weights.find((row) => row.instrument_id === id)?.symbol ?? id)}</dt>
              <dd>{amount.format(Number(pnl))} CNY</dd>
            </div>)}
            <div><dt>毛股息</dt><dd>{amount.format(Number(attribution.result.gross_dividend))} CNY</dd></div>
            <div><dt>股息税</dt><dd>{amount.format(Number(attribution.result.dividend_tax))} CNY</dd></div>
            <div><dt>佣金</dt><dd>{amount.format(Number(attribution.result.trading_commission))} CNY</dd></div>
            <div><dt>交易税</dt><dd>{amount.format(Number(attribution.result.trading_tax))} CNY</dd></div>
            <div><dt>其他交易费用</dt><dd>{amount.format(Number(attribution.result.other_trading_fee))} CNY</dd></div>
          </FactGrid>
        </details>
      </section>}
      <details className="text-sm">
        <summary className="cursor-pointer">冻结证据摘要</summary>
        <dl className="mt-2 flex flex-col gap-2">
          <div><dt>核验证据</dt><dd className="break-all">{record.evidence_hash}</dd></div>
          <div><dt>原决定证据</dt><dd className="break-all">{evidence.decision_evidence_hash}</dd></div>
          {attribution?.result && <div><dt>原生归因结果</dt><dd className="break-all">{attribution.result.performance_hash}</dd></div>}
        </dl>
      </details>
    </CardContent>
  </Card>;
}
