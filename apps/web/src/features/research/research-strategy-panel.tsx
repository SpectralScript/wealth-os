import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { BacktestRunRead } from "@/types/backtest";
import type { StrategyRead, StrategyRunRead } from "@/types/strategy";

import {
  formatDateTime,
  formatPercent,
  metricText,
  runStatusText,
  symbolsText,
} from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchStrategyPanelProps = {
  strategies: StrategyRead[];
  selectedStrategyCode: string;
  runs: StrategyRunRead[];
  backtests: BacktestRunRead[];
};

export function ResearchStrategyPanel({
  strategies,
  selectedStrategyCode,
  runs,
  backtests,
}: ResearchStrategyPanelProps) {
  const selectedStrategy =
    strategies.find((strategy) => strategy.code === selectedStrategyCode) ?? strategies[0] ?? null;
  const selectedStrategyBacktests = selectedStrategy
    ? backtests.filter((run) => run.strategy_code === selectedStrategy.code)
    : backtests;
  const visibleBacktests =
    selectedStrategyBacktests.length > 0 ? selectedStrategyBacktests : backtests;

  return (
    <>
      <ResearchSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-5">
          <ResearchMetric label="策略" value={strategies.length} />
          <ResearchMetric label="运行记录" value={runs.length} />
          <ResearchMetric label="最近回测" value={backtests.length} />
          <ResearchMetric
            label="当前策略"
            value={selectedStrategy?.code ?? "-"}
          />
        </div>
      </ResearchSection>

      <ResearchSection
        description="统一呈现策略版本、核心参数和启用状态，作为运行与回测结果的解释基础。"
        title="策略版本"
      >
        <div className="grid gap-4 xl:grid-cols-2">
          {strategies.map((strategy) => (
            <Card className="bg-muted/20 shadow-none" key={strategy.id}>
              <CardContent className="p-4">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <h3 className="text-base font-semibold text-foreground">{strategy.name}</h3>
                    <p className="mt-1 text-sm text-primary">{strategy.code}</p>
                  </div>
                  <Badge variant="outline">{strategy.is_active ? "启用" : "停用"}</Badge>
                </div>
                {strategy.description ? (
                  <p className="mt-3 text-sm leading-6 text-muted-foreground">
                    {strategy.description}
                  </p>
                ) : null}
                <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-3">
                <div>
                  <dt className="text-xs text-muted-foreground">版本</dt>
                  <dd className="mt-1 font-medium text-foreground">
                    版本 {strategy.current_version?.version ?? "未配置"}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">回看窗口</dt>
                  <dd className="mt-1 font-medium text-foreground">
                    {String(strategy.current_version?.parameters.lookback ?? "-")}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">阈值</dt>
                  <dd className="mt-1 font-medium text-foreground">
                    {String(strategy.current_version?.parameters.threshold ?? "-")}
                  </dd>
                </div>
                </dl>
              </CardContent>
            </Card>
          ))}
          {strategies.length === 0 ? (
            <EmptyState>尚未配置策略。</EmptyState>
          ) : null}
        </div>
      </ResearchSection>

      <div className="grid gap-6 xl:grid-cols-2">
        <ResearchSection title="运行记录">
          <div className="flex flex-col gap-3">
            {runs.map((run) => (
              <Card className="shadow-none" key={run.id}>
                <CardContent className="p-4">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <p className="font-medium text-foreground">{run.strategy_code}</p>
                      <p className="mt-1 text-sm text-muted-foreground">
                        {run.strategy_version} / {run.run_type} / {formatDateTime(run.started_at)}
                      </p>
                    </div>
                    <StatusPill tone={run.status === "completed" ? "ok" : "neutral"}>
                      {runStatusText(run.status)}
                    </StatusPill>
                  </div>
                  {run.message ? <p className="mt-3 text-sm text-foreground">{run.message}</p> : null}
                </CardContent>
              </Card>
            ))}
            {runs.length === 0 ? (
              <EmptyState>暂无策略运行记录。</EmptyState>
            ) : null}
          </div>
        </ResearchSection>
      </div>

      <ResearchSection
        description="通过收益、回撤和交易次数校验策略稳定性，作为信号进入交易前的验证依据。"
        title="回测验证"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>回测</TableHead>
              <TableHead>标的</TableHead>
              <TableHead>指标</TableHead>
              <TableHead>后续处理</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {visibleBacktests.map((run) => (
              <TableRow key={run.id}>
                <TableCell>
                  <div className="font-medium text-foreground">{run.name}</div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    {run.start_date} 至 {run.end_date}
                  </div>
                </TableCell>
                <TableCell>
                  {run.market} / {symbolsText(run)}
                </TableCell>
                <TableCell>
                  <div className="flex flex-col gap-1">
                    <span>总收益率 {formatPercent(run.report?.metrics.total_return)}</span>
                    <span className="text-muted-foreground">
                      最大回撤 {formatPercent(run.report?.metrics.max_drawdown)} / 交易数{" "}
                      {metricText(run.report?.metrics.trade_count)}
                    </span>
                  </div>
                </TableCell>
                <TableCell>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research?tab=strategy-validation">查看验证</Link>
                  </Button>
                </TableCell>
              </TableRow>
            ))}
            {visibleBacktests.length === 0 ? (
              <TableRow>
                <TableCell className="text-muted-foreground" colSpan={4}>
                  暂无策略回测记录。
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>
    </>
  );
}
