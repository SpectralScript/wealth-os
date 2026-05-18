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
import type { SignalRead } from "@/types/strategy";

import { directionText, formatPercent, runStatusText } from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchSignalPanelProps = {
  signals: SignalRead[];
};

export function ResearchSignalPanel({ signals }: ResearchSignalPanelProps) {
  const activeSignals = signals.filter((signal) => signal.status === "active");
  const buySignals = signals.filter((signal) => signal.direction === "buy");
  const sellSignals = signals.filter((signal) => signal.direction === "sell");
  const strategyCount = new Set(signals.map((signal) => signal.strategy_code)).size;

  return (
    <>
      <ResearchSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <ResearchMetric label="活跃信号" value={activeSignals.length} />
          <ResearchMetric label="买入信号" value={buySignals.length} />
          <ResearchMetric label="卖出信号" value={sellSignals.length} />
          <ResearchMetric label="策略来源" value={strategyCount} />
        </div>
      </ResearchSection>

      <ResearchSection
        description="集中呈现策略信号、方向、置信度和处理状态，作为进入交易前的候选清单。"
        title="信号队列"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>标的</TableHead>
              <TableHead>策略</TableHead>
              <TableHead>方向</TableHead>
              <TableHead>置信度</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>后续处理</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {signals.map((signal) => (
              <TableRow key={signal.id}>
                <TableCell>
                  <div className="font-medium text-foreground">{signal.symbol}</div>
                  <div className="mt-1 text-xs text-muted-foreground">{signal.market}</div>
                </TableCell>
                <TableCell>
                  <div className="font-medium text-foreground">{signal.strategy_code}</div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    {signal.strategy_version}
                  </div>
                </TableCell>
                <TableCell>{directionText(signal.direction)}</TableCell>
                <TableCell>{formatPercent(signal.confidence)}</TableCell>
                <TableCell>
                  <StatusPill tone={signal.status === "active" ? "degraded" : "neutral"}>
                    {runStatusText(signal.status)}
                  </StatusPill>
                </TableCell>
                <TableCell>
                  {signal.status === "active" ? (
                    <Button asChild size="sm" variant="outline">
                      <Link
                        href={`/trading?tab=orders&source_type=signal&source_id=${signal.id}`}
                      >
                        生成订单草稿
                      </Link>
                    </Button>
                  ) : (
                    <span className="text-sm text-muted-foreground">无需操作</span>
                  )}
                </TableCell>
              </TableRow>
            ))}
            {signals.length === 0 ? (
              <TableRow>
                <TableCell className="text-muted-foreground" colSpan={6}>
                  暂无待处理策略信号。
                </TableCell>
              </TableRow>
            ) : null}
          </TableBody>
        </Table>
      </ResearchSection>

      <ResearchSection
        description="保留每条信号的触发依据，便于进入交易前复核。"
        title="触发依据"
      >
        <div className="grid gap-3 xl:grid-cols-2">
          {signals.map((signal) => (
            <Card className="shadow-none" key={signal.id}>
              <CardContent className="p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="secondary">{signal.strategy_code}</Badge>
                  <Badge variant="secondary">{directionText(signal.direction)}</Badge>
                  <Badge variant="outline">{signal.symbol}</Badge>
                </div>
                <p className="mt-3 text-sm leading-6 text-muted-foreground">{signal.reason}</p>
              </CardContent>
            </Card>
          ))}
          {signals.length === 0 ? (
            <EmptyState>暂无信号触发依据。</EmptyState>
          ) : null}
        </div>
      </ResearchSection>
    </>
  );
}
