import Link from "next/link";

import { EvidenceList } from "@/components/layout/evidence-list";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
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
  runTypeText,
  symbolsText,
} from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchStrategyPanelProps = {
  strategies: StrategyRead[];
  selectedStrategyCode: string;
  runs: StrategyRunRead[];
  backtests: BacktestRunRead[];
};

const researchDataHref = "/data/items?dataset=cn_a_daily_bars";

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
                <EvidenceList
                  className="mt-4 border-0 bg-transparent p-0"
                  emptyTitle="暂无策略参数"
                  gridClassName="sm:grid-cols-3"
                  itemClassName="border-0 bg-muted/20"
                  items={strategyEvidenceItems(strategy)}
                />
              </CardContent>
            </Card>
          ))}
          {strategies.length === 0 ? (
            <EmptyState title="尚未配置策略"
              action={
                <EmptyActionGroup label="策略配置恢复路径">
                  <Button asChild size="sm">
                    <Link href={researchDataHref}>配置研究数据</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/market-rules">查看市场规则</Link>
                  </Button>
                </EmptyActionGroup>
            }
          >
              尚未配置策略。先配置研究数据、市场规则和策略版本，再运行验证形成信号依据。
            </EmptyState>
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
                        {run.strategy_version} / {runTypeText(run.run_type)} /{" "}
                        {formatDateTime(run.started_at)}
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
              <EmptyState title="暂无策略运行记录"
                action={
                  <EmptyActionGroup label="策略运行恢复路径">
                    <Button asChild size="sm" variant="outline">
                      <Link href="/research/strategy-validation">查看策略验证</Link>
                    </Button>
                    <Button asChild size="sm" variant="outline">
                      <Link href={researchDataHref}>配置研究数据</Link>
                    </Button>
                  </EmptyActionGroup>
                }
              >
                暂无策略运行记录。先确认策略版本和数据窗口，再触发运行，生成可复查的信号来源。
              </EmptyState>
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
                    <Link href="/research/strategy-validation">查看验证</Link>
                  </Button>
                </TableCell>
              </TableRow>
            ))}
            {visibleBacktests.length === 0 ? (
              <TableRow>
                <TableCell colSpan={4}>
                  <EmptyState title="暂无策略回测记录"
                    action={
                      <EmptyActionGroup label="策略回测恢复路径">
                        <Button asChild size="sm">
                          <Link href="/research/strategy-validation">查看策略验证</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href={researchDataHref}>配置研究数据</Link>
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    暂无策略回测记录。先补齐行情和市场规则，再通过收益、回撤和交易次数判断策略是否值得进入信号队列。
                  </EmptyState>
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>
    </>
  );
}

function strategyEvidenceItems(strategy: StrategyRead) {
  return [
    { label: "版本", value: `版本 ${strategy.current_version?.version ?? "未配置"}` },
    {
      label: "回看窗口",
      value: String(strategy.current_version?.parameters.lookback ?? "-"),
    },
    {
      label: "阈值",
      value: String(strategy.current_version?.parameters.threshold ?? "-"),
    },
  ];
}
