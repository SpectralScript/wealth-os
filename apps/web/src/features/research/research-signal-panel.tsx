import Link from "next/link";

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
import type { SignalRead } from "@/types/strategy";

import { directionText, formatPercent, runStatusText } from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchSignalPanelProps = {
  highlightedSignalId?: string | null;
  signals: SignalRead[];
};

export function ResearchSignalPanel({
  highlightedSignalId = null,
  signals,
}: ResearchSignalPanelProps) {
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
            {signals.map((signal) => {
              const draftAction = signalDraftAction(signal);
              const isHighlighted = signal.id === highlightedSignalId;

              return (
                <TableRow key={signal.id}>
                  <TableCell>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-foreground">{signal.symbol}</span>
                      {isHighlighted ? (
                        <StatusPill tone="degraded">当前待确认</StatusPill>
                      ) : null}
                    </div>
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
                      <div className="flex flex-col items-start gap-2">
                        <StatusPill tone={draftAction.tone}>{draftAction.readiness}</StatusPill>
                        <Button asChild size="sm" variant="outline">
                          <Link href={draftAction.href}>{draftAction.label}</Link>
                        </Button>
                      </div>
                    ) : (
                      <span className="text-sm text-muted-foreground">无需操作</span>
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
            {signals.length === 0 ? (
              <TableRow>
                <TableCell colSpan={6}>
                  <EmptyState title="暂无待处理策略信号"
                    action={
                      <EmptyActionGroup label="待处理策略信号恢复路径">
                        <Button asChild size="sm">
                          <Link href="/research/strategy-validation">查看策略验证</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href="/research/instrument-pool">管理标的范围</Link>
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    暂无待处理策略信号。先回到策略验证确认最近运行与回测结果，再决定是否生成交易意图。
                  </EmptyState>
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
            <EmptyState title="暂无信号触发依据"
              action={
                <EmptyActionGroup label="信号触发依据恢复路径">
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/strategy-validation">查看策略验证</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/instrument-pool">管理标的范围</Link>
                  </Button>
                </EmptyActionGroup>
            }
          >
              暂无信号触发依据。先补齐策略运行、行情窗口和候选标的，确保每个信号都有可复查的触发原因。
            </EmptyState>
          ) : null}
        </div>
      </ResearchSection>
    </>
  );
}

function signalDraftHref(signal: SignalRead) {
  const params = new URLSearchParams({
    market: signal.market,
    side: signal.direction === "sell" ? "sell" : "buy",
    source_id: signal.id,
    source_type: "signal",
    symbol: signal.symbol,
  });
  const suggestedQuantity = signalDetailText(signal.details, "suggested_quantity");
  const suggestedLimitPrice =
    signalDetailText(signal.details, "suggested_limit_price") ??
    signalDetailText(signal.details, "latest_close");
  if (suggestedQuantity) {
    params.set("quantity", suggestedQuantity);
  }
  if (suggestedLimitPrice) {
    params.set("limit_price", suggestedLimitPrice);
  }

  return `/trading/plans?${params.toString()}`;
}

function signalDraftAction(signal: SignalRead) {
  const missingFields = [];
  if (!signalDetailText(signal.details, "suggested_quantity")) {
    missingFields.push("数量");
  }
  if (
    !signalDetailText(signal.details, "suggested_limit_price") &&
    !signalDetailText(signal.details, "latest_close")
  ) {
    missingFields.push("限价");
  }

  if (missingFields.length > 0) {
    return {
      href: signalDraftHref(signal),
      label: "补充交易参数",
      readiness: `缺少${missingFields.join("和")}`,
      tone: "degraded" as const,
    };
  }

  const quantity = signalDetailText(signal.details, "suggested_quantity");
  const limitPrice =
    signalDetailText(signal.details, "suggested_limit_price") ??
    signalDetailText(signal.details, "latest_close");

  return {
    href: signalDraftHref(signal),
    label: "生成交易意图",
    readiness: `参数完整：${directionText(signal.direction)} ${signal.symbol} · ${formatSignalQuantity(quantity)} 股 · 限价 ${formatSignalPrice(limitPrice)}`,
    tone: "ok" as const,
  };
}

function signalDetailText(details: Record<string, unknown>, key: string) {
  const value = details[key];
  if (typeof value === "string") {
    const trimmed = value.trim();
    return trimmed || null;
  }
  if (typeof value === "number" && Number.isFinite(value)) {
    return String(value);
  }
  return null;
}

function formatSignalQuantity(value: string | null) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return value ?? "-";
  }

  return numeric.toLocaleString("zh-CN", {
    maximumFractionDigits: 0,
  });
}

function formatSignalPrice(value: string | null) {
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return value ?? "-";
  }

  return numeric.toLocaleString("zh-CN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}
