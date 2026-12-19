import { instrumentLink } from "@/features/market/instrument-link";
import { useStockLabel } from "@/features/market/stock-label";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { ProposalRead } from "@/lib/api/adjustment-proposals";
import { formatChinaDateTime } from "@/lib/time";

const formatPercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });
const money = new Intl.NumberFormat("zh-CN", { style: "currency", currency: "CNY" });
const percent = (value: string | number) => formatPercent.format(Number(value));
const scenarios = { minimum_variance: "降低波动方案", limited_turnover: "低换手方案" };
const status = { QUEUED: "排队中", RUNNING: "计算中", SUCCEEDED: "计算完成", FAILED: "计算失败", CANCELLED: "已取消" };

export function AdjustmentProposalResult({ report, portfolio, account, anchor = "adjustment-proposal", decisionLink = true }: {
  report: ProposalRead; portfolio: string; account: string; anchor?: string; decisionLink?: boolean;
}) {
  const stockLabel = useStockLabel();
  const { evidence, policy, result, run_status: runStatus } = report;
  const params = new URLSearchParams({ portfolio, account });
  return <Card id={anchor}>
    <CardHeader>
      <InlineGroup>
        <CardTitle asChild><h2>固定调整建议</h2></CardTitle>
        <Badge variant="secondary">{status[runStatus]}</Badge>
      </InlineGroup>
      <CardDescription>{formatChinaDateTime(evidence.valued_at)} · {money.format(Number(evidence.total_equity))}</CardDescription>
    </CardHeader>
    <CardContent layout="stack" spacing="roomy">
      {report.eligibility === "risk_unavailable" && <p role="status">账本或来源风险已失效，保留历史结果供核对。</p>}
      {report.eligibility === "exception_inactive" && <p role="status">冻结时引用的风险例外已失效，需要重新核对风险并生成建议。</p>}
      {(runStatus === "QUEUED" || runStatus === "RUNNING") && <p role="status">正在等待后台生成调整方案。</p>}
      {(runStatus === "FAILED" || runStatus === "CANCELLED") && <p role="status">当前没有计算结果，可前往运行控制台查看详情。</p>}
      <FactGrid columns={3} className="gap-3">
        <Fact label="当前组合年化波动率" value={percent(evidence.baseline_volatility)} />
        <Fact label="年化波动率业务上限" value={percent(evidence.limits.annualized_volatility)} />
        <Fact label="单证券权重上限" value={percent(evidence.limits.single_security_weight)} />
        <Fact label="现金权重上限" value={percent(policy.cash_ceiling)} />
        <Fact label="线性成本假设" value={`${policy.linear_cost_bps} bps`} />
        {evidence.risk_exception_expires_at && <Fact label="来源风险例外到期"
          value={formatChinaDateTime(evidence.risk_exception_expires_at)} />}
      </FactGrid>
      {result && <>
        <p className="text-sm text-muted-foreground">两个方案均以降低组合方差为目标。成本按非现金双边名义额估算，适用于方案比较。</p>
        <div className="grid min-w-0 gap-4 lg:grid-cols-2">
          {result.alternatives.map((alternative) => <Card key={alternative.scenario} role="region"
            aria-label={scenarios[alternative.scenario]} className="min-w-0">
            <CardHeading title={scenarios[alternative.scenario]} />
            <CardContent className="flex flex-col items-start gap-3">
            <dl><Fact label="单向换手上限" value={percent(alternative.scenario === "minimum_variance"
              ? policy.turnover_ceiling : policy.limited_turnover_ceiling)} /></dl>
            {alternative.native ? <>
              <Badge variant={report.volatility_blocked.includes(alternative.scenario) ? "destructive" : "outline"}>
                {report.volatility_blocked.includes(alternative.scenario) ? "超出年化波动率上限" : "通过年化波动率阈值"}
              </Badge>
              <FactGrid columns={2} className="gap-3">
                <Fact label="年化波动率" value={percent(alternative.native.annualized_volatility)} />
                <Fact label="单向换手" value={percent(alternative.native.turnover)} />
                <Fact label="双边名义额" value={money.format(Number(alternative.native.traded_notional))} />
                <Fact label="估算成本" value={money.format(Number(alternative.native.estimated_cost))} />
              </FactGrid>
              <Table>
                <TableHeader><TableRow><TableHead scope="col">资产</TableHead>
                  <TableHead scope="col" className="text-right">当前</TableHead><TableHead scope="col" className="text-right">候选</TableHead>
                </TableRow></TableHeader>
                <TableBody>{evidence.exposures.map((row) => <TableRow key={row.instrument_id}>
                  <TableCell className="whitespace-normal break-all">{instrumentLink(row.symbol)}</TableCell>
                  <TableCell className="text-right tabular-nums">{percent(row.weight)}</TableCell>
                  <TableCell className="text-right tabular-nums">{percent(alternative.native!.weights[row.instrument_id])}</TableCell>
                </TableRow>)}</TableBody>
              </Table>
            </> : <>
              <Badge variant="destructive">{alternative.reason_code === "no_deterministic_feasible_start" ? "未找到可行起点" : "约束不可行"}</Badge>
              <p className="text-sm">{alternative.reason}</p>
            </>}
            <details className="w-full text-sm">
              <summary className="cursor-pointer focus-visible:outline-ring">约束与计算证据</summary>
              <ul className="my-2 flex flex-col gap-2">
                {alternative.constraints.map((row) => <li key={row.code} className="break-all">
                  {row.code.startsWith("asset:") ? stockLabel(evidence.exposures.find((item) =>
                    `asset:${item.instrument_id}` === row.code)?.symbol ?? row.label) : row.label} · {percent(row.value)}
                  {row.maximum !== null && ` / 上限 ${percent(row.maximum)}`} · {row.passed ? "通过" : "超限"}
                </li>)}
              </ul>
              <dl className="flex flex-col gap-2">
                <Fact label="优化请求摘要" value={alternative.request_hash} />
                {alternative.native && <>
                  <Fact label="优化结果摘要" value={alternative.native.optimization_hash} />
                  <Fact label="成本估算摘要" value={alternative.native.cost_hash} />
                </>}
                {alternative.failure_hash && <Fact label="未求解证据摘要" value={alternative.failure_hash} />}
              </dl>
            </details>
            </CardContent>
          </Card>)}
        </div>
      </>}
      <InlineGroup align="stretch">
        <Button asChild variant="outline" size="sm"><Link href={`/portfolio/performance?${params}&valuation=${evidence.valuation_id}`}>固定估值</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/risk/exposures?${params}&assessment=${evidence.risk_id}`}>来源风险</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={`/tasks/runs?runId=${report.run_id}#run-detail`}>调整建议运行</Link></Button>
        {decisionLink && <Button asChild variant="outline" size="sm"><Link href={`/decisions/records?${params}&proposal=${report.id}`}>核对并记录决定</Link></Button>}
      </InlineGroup>
      <details className="w-full text-sm">
        <summary className="cursor-pointer focus-visible:outline-ring">固定证据</summary>
        <dl className="flex flex-col gap-2">
          <Fact label="固定估值摘要" value={evidence.valuation_hash} />
          <Fact label="来源风险结果摘要" value={evidence.risk_result_hash} />
          <Fact label="调整输入摘要" value={report.input_hash} />
          <Fact label="调整源码环境" value={report.source_identity} />
          {report.result_hash && <Fact label="调整结果摘要" value={report.result_hash} />}
        </dl>
      </details>
    </CardContent>
  </Card>;
}
