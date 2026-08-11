"use client";

import Link from "next/link";
import {
  ArrowRight,
  ClipboardCheck,
  Database,
  ListChecks,
  RefreshCcw,
  Wallet,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { ActionList } from "@/components/layout/action-list";
import { CardGrid, PageStack } from "@/components/layout/page-layout";
import { PageIntroCard } from "@/components/layout/page-intro-card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { EmptyActionGroup, EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { timelineItemTypeText, timelineStatusText } from "@/features/trading/trading-format";
import { fetchDashboardOverview } from "@/lib/api/dashboard";
import { formatChinaDateTime } from "@/lib/time";
import { cn } from "@/lib/utils";
import type {
  DashboardDataSummaryRead,
  DashboardProjectionRead,
  DashboardReviewSummaryRead,
  DashboardSettingsSummaryRead,
  DashboardTradingSummaryRead,
  DashboardWorkflowRead,
} from "@/types/dashboard";

import type { DashboardWorkflow } from "./dashboard-workflow-model";
import { InvestmentWorkflowCard } from "./investment-workflow-card";
import { WorkflowRunSpotlight } from "./workflow-run-spotlight";

type DashboardState =
  | { status: "loading" }
  | { status: "ready"; projection: DashboardProjectionRead }
  | { status: "error"; message: string };

function formatMoney(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") {
    return "-";
  }

  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return String(value);
  }

  return numeric.toLocaleString("zh-CN", {
    maximumFractionDigits: 0,
  });
}

function formatPercent(value: string | number | null | undefined) {
  if (value === null || value === undefined || value === "") {
    return "-";
  }

  const numeric = Number(value);
  if (!Number.isFinite(numeric)) {
    return String(value);
  }

  return `${(numeric * 100).toLocaleString("zh-CN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  })}%`;
}

function formatDateTime(value: string | null | undefined) {
  if (!value) {
    return "暂无时间";
  }

  return formatChinaDateTime(value);
}

function dataStatusTone(status: string | null | undefined): StatusTone {
  if (status === "ready" || status === "ok" || status === "OK") {
    return "ok";
  }

  if (status === "failed" || status === "FAILED") {
    return "failed";
  }

  if (status === "degraded" || status === "DEGRADED") {
    return "degraded";
  }

  return "neutral";
}

function toDashboardWorkflow(read: DashboardWorkflowRead): DashboardWorkflow {
  const steps = read.steps.map((step) => ({
    key: step.key,
    title: step.title,
    description: step.description,
    evidence: step.evidence,
    href: step.href,
    iconKey: step.icon_key,
    status: step.status,
    statusLabel: step.status_label,
    actionLabel: step.action_label ?? undefined,
    actionType: step.action_type,
    isCurrent: step.is_current,
  }));

  return {
    completedCount: read.completed_count,
    totalCount: read.total_count,
    currentStep: steps.find((step) => step.isCurrent) ?? null,
    steps,
  };
}

export function InternalDashboard() {
  const { accessToken, user } = useSession();
  const [state, setState] = useState<DashboardState>({ status: "loading" });
  const [isRefreshing, setIsRefreshing] = useState(false);

  const loadDashboard = useCallback(async () => {
    if (!accessToken) {
      return;
    }

    try {
      const projection = await fetchDashboardOverview(accessToken);
      setState({ status: "ready", projection });
    } catch (error) {
      setState({
        status: "error",
        message: error instanceof Error ? error.message : "今日总览加载失败。",
      });
    }
  }, [accessToken]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const handleRefresh = async () => {
    setIsRefreshing(true);
    try {
      await loadDashboard();
    } finally {
      setIsRefreshing(false);
    }
  };

  if (state.status === "loading") {
    return <DashboardSkeleton />;
  }

  if (state.status === "error") {
    return (
      <PageStack>
        <PageIntroCard
          description="今日决策工作流暂时无法读取，请恢复后端投影后再继续处理组合事项。"
          title="今日总览"
        />
        <Alert variant="destructive">
          <AlertDescription>{state.message}</AlertDescription>
        </Alert>
        <Button className="self-start" onClick={handleRefresh} type="button" variant="outline">
          <RefreshCcw data-icon="inline-start" />
          重新加载
        </Button>
      </PageStack>
    );
  }

  const { projection } = state;
  const { data, research, review, settings, trading, verdict } = projection;
  const priorityItems = projection.priority_items.map((item) => ({
    ...item,
    actionLabel: item.action_label,
  }));
  const activeSignalCount = research.active_signal_count;
  const dataActionHref = data.action_href;
  const researchSignalHref = research.signal_action_href;
  const latestTimeline = trading.timeline.slice(0, 5);
  const workflow = toDashboardWorkflow(projection.workflow);

  return (
    <PageStack>
      <PageIntroCard
        actionItems={[
          { href: "/workflows", label: "查看工作流" },
          { href: "/trading/rebalance", label: "查看再平衡建议" },
          { href: "/data/runs", label: "同步数据" },
          { href: "/reviews/journal", label: "打开复盘" },
        ]}
        actionsLabel="今日快捷入口"
        aside={(
          <div className="flex flex-col gap-2 lg:items-end">
            <StatusPill tone={verdict.tone}>{verdict.label}</StatusPill>
            <p className="max-w-sm text-sm leading-6 text-muted-foreground lg:text-right">
              {verdict.description}
            </p>
          </div>
        )}
        description={`${user?.display_name ?? "投资者"}，这里先呈现阻断、人工确认与唯一下一步，再汇总数据、研究、组合、风险和复盘。`}
        title="今日"
      />

      {projection.findings.length > 0 ? (
        <Alert variant="destructive">
          <AlertDescription>{projection.findings.join("；")}</AlertDescription>
        </Alert>
      ) : null}

      <WorkflowRunSpotlight accessToken={accessToken ?? ""} />

      <InvestmentWorkflowCard
        accessToken={accessToken ?? ""}
        onPortfolioCreated={loadDashboard}
        workflow={workflow}
      />

      <CardGrid className="sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-5">
        <MetricCard
          icon={Wallet}
          label="总权益"
          value={formatMoney(trading.portfolio_summary?.total_equity)}
          description={`可用现金 ${formatMoney(trading.portfolio_summary?.available_cash)}`}
          actionLabel="去查看账户与持仓"
          href="/trading/positions"
        />
        <MetricCard
          icon={ListChecks}
          label="组合风险待办"
          value={`${trading.summary.pending_risk_count + trading.summary.warn_order_plan_count}`}
          description={`${trading.summary.pending_risk_count} 个待检查 / ${trading.summary.warn_order_plan_count} 个预警`}
          actionLabel="去检查组合风险"
          href="/trading/risk"
        />
        <MetricCard
          icon={Database}
          label="数据事项"
          value={`${data.open_quality_issue_count}`}
          description={`${data.running_job_count} 个任务运行中`}
          actionLabel="去核验数据事项"
          href={dataActionHref}
        />
        <MetricCard
          icon={ClipboardCheck}
          label="研究信号"
          value={`${activeSignalCount}`}
          description={`${activeSignalCount} 条待确认`}
          actionLabel="去确认研究信号"
          href={researchSignalHref}
        />
        <MetricCard
          icon={ClipboardCheck}
          label="本期复盘"
          value={formatPercent(review?.total_return_rate)}
          description={`${review?.open_action_item_count ?? 0} 个待完成事项`}
          actionLabel="去完成本期复盘"
          href="/reviews/journal"
        />
      </CardGrid>

      <section>
        <Card className="bg-card/90 shadow-panel">
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="text-lg">优先处理队列</CardTitle>
              <CardDescription>
                按安全、数据、研究、风控和复盘顺序聚合今天最该先处理的事项。
              </CardDescription>
            </div>
            <Button disabled={isRefreshing} onClick={handleRefresh} size="sm" type="button" variant="outline">
              <RefreshCcw data-icon="inline-start" />
              {isRefreshing ? "刷新中" : "刷新数据"}
            </Button>
          </CardHeader>
          <CardContent>
            <ActionList
              emptyActionItems={[
                { href: "/data/assets", label: "检查数据" },
                { href: "/research/signal-desk", label: "复查信号", variant: "outline" },
                { href: "/reviews/journal", label: "记录复盘", variant: "outline" },
              ]}
              emptyActionsLabel="今日待办巡检路径"
              emptyDescription="风控、数据、系统和复盘均无必须立即处理的事项。"
              emptyTitle="暂无今日待办"
              items={priorityItems}
            />
          </CardContent>
        </Card>
      </section>

      <CardGrid className="gap-6 xl:grid-cols-3">
        <TradingRiskCard trading={trading} settings={settings} />
        <DataReadinessCard data={data} />
        <ReviewCard review={review} trading={trading} />
      </CardGrid>

      <CardGrid className="gap-6 xl:grid-cols-[0.9fr_1.1fr]">
        <PositionCard trading={trading} />
        <TimelineCard items={latestTimeline} />
      </CardGrid>
    </PageStack>
  );
}

function DashboardSkeleton() {
  return (
    <PageStack>
      <LoadingState>正在汇总今日总览...</LoadingState>
      <CardGrid className="sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-5">
        {[0, 1, 2, 3, 4].map((item) => (
          <Skeleton className="h-32 rounded-lg" key={item} />
        ))}
      </CardGrid>
      <CardGrid className="gap-6 xl:grid-cols-[1.25fr_0.75fr]">
        <Skeleton className="h-80 rounded-lg" />
        <Skeleton className="h-80 rounded-lg" />
      </CardGrid>
    </PageStack>
  );
}

function MetricCard({
  icon: Icon,
  label,
  value,
  description,
  actionLabel,
  href,
}: {
  icon: typeof Wallet;
  label: string;
  value: string;
  description: string;
  actionLabel: string;
  href: string;
}) {
  return (
    <Card className="min-w-0 bg-card/90 shadow-panel transition hover:-translate-y-0.5 hover:border-primary/40">
      <CardHeader className="p-5 pb-3">
        <div className="flex items-center justify-between gap-3">
          <CardDescription>{label}</CardDescription>
          <Icon className="text-muted-foreground" />
        </div>
        <CardTitle className="break-words text-3xl tabular-nums tracking-tight">{value}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col items-start gap-3 px-5 pb-5 pt-0">
        <p className="min-h-5 text-sm leading-5 text-muted-foreground">{description}</p>
        <Button asChild className="w-full justify-between" size="sm" variant="ghost">
          <Link href={href}>
            {actionLabel}
            <ArrowRight data-icon="inline-end" />
          </Link>
        </Button>
      </CardContent>
    </Card>
  );
}

function TradingRiskCard({
  trading,
  settings,
}: {
  trading: DashboardTradingSummaryRead;
  settings: DashboardSettingsSummaryRead;
}) {
  const emergencyStop = trading.summary.emergency_stop_active || settings.emergency_stop_active;
  const liveTrading = trading.summary.live_trading_enabled || settings.live_trading_enabled;
  const brokerCount = settings.broker_connection_count;

  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader>
        <CardTitle className="text-lg">风控与交易状态</CardTitle>
        <CardDescription>判断今天是否可以推进交易动作。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <StatusLine
          label="安全门"
          value={emergencyStop ? "已阻断" : "正常"}
          tone={emergencyStop ? "failed" : "ok"}
        />
        <StatusLine
          label="实盘权限"
          value={liveTrading ? "已开启" : "未开启"}
          tone={liveTrading ? "degraded" : "neutral"}
        />
        <StatusLine
          label="交易连接"
          value={`${brokerCount} 个连接`}
          tone={brokerCount > 0 ? "ok" : "neutral"}
        />
        <Separator />
        <div className="grid grid-cols-3 gap-2 text-center">
          <RiskCount label="通过" tone="ok" value={trading.risk_summary.PASS ?? 0} />
          <RiskCount label="预警" tone="degraded" value={trading.risk_summary.WARN ?? 0} />
          <RiskCount label="阻断" tone="failed" value={trading.risk_summary.BLOCK ?? 0} />
        </div>
      </CardContent>
    </Card>
  );
}

function DataReadinessCard({ data }: { data: DashboardDataSummaryRead }) {
  const rows = [
    { label: "可用项目", value: data.ready_dataset_count, tone: "ok" as const },
    { label: "降级项目", value: data.degraded_dataset_count, tone: "degraded" as const },
    { label: "失败项目", value: data.failed_dataset_count, tone: "failed" as const },
    { label: "运行任务", value: data.running_job_count, tone: "neutral" as const },
  ];
  const qualityActionHref = data.action_href;

  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader>
        <CardTitle className="text-lg">数据可用性</CardTitle>
        <CardDescription>确认研究和交易读取的是可信数据。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {rows.map((row) => (
          <StatusLine
            key={row.label}
            label={row.label}
            value={`${row.value}`}
            tone={row.tone}
          />
        ))}
        <Separator />
        <div className="grid gap-2">
          {data.datasets.map((dataset) => (
            <div
              className="rounded-md border border-border bg-muted/20 px-3 py-2"
              key={dataset.code}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-medium text-foreground">{dataset.name}</p>
                <StatusPill tone={dataStatusTone(dataset.status)}>
                  {dataset.status}
                </StatusPill>
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                <Badge variant="secondary">最新数据：{formatDateTime(dataset.latest_data_at)}</Badge>
                <Badge variant={dataset.open_quality_issue_count > 0 ? "destructive" : "secondary"}>
                  质量问题：{dataset.open_quality_issue_count} 个
                </Badge>
              </div>
              {dataset.status_reason ? (
                <p className="mt-1 text-xs leading-5 text-muted-foreground">
                  {dataset.status_reason}
                </p>
              ) : null}
            </div>
          ))}
          {data.datasets.length === 0 ? <Badge variant="secondary">暂无数据项</Badge> : null}
        </div>
        <Button asChild className="self-start" size="sm" variant="outline">
          <Link href={qualityActionHref}>
            {data.open_quality_issue_count > 0 ? "处理数据问题" : "查看数据项"}
          </Link>
        </Button>
      </CardContent>
    </Card>
  );
}

function ReviewCard({
  review,
  trading,
}: {
  review: DashboardReviewSummaryRead | null;
  trading: DashboardTradingSummaryRead;
}) {
  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader>
        <CardTitle className="text-lg">复盘进度</CardTitle>
        <CardDescription>把结果、行为和改进动作放回流程。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <StatusLine
          label="本期收益率"
          value={formatPercent(review?.total_return_rate)}
          tone={(Number(review?.total_return_rate ?? 0) >= 0 ? "ok" : "failed")}
        />
        <StatusLine
          label="待完成事项"
          value={`${review?.open_action_item_count ?? 0} 项`}
          tone={(review?.open_action_item_count ?? 0) > 0 ? "degraded" : "ok"}
        />
        <StatusLine
          label="今日成交"
          value={`${trading.summary.trade_count} 条`}
          tone={trading.summary.trade_count > 0 ? "degraded" : "neutral"}
        />
        <Separator />
        <Button asChild variant="outline">
          <Link href="/reviews/journal">
            进入复盘
            <ArrowRight data-icon="inline-end" />
          </Link>
        </Button>
      </CardContent>
    </Card>
  );
}

function PositionCard({ trading }: { trading: DashboardTradingSummaryRead }) {
  const positions = trading.positions.slice(0, 5);

  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader>
        <CardTitle className="text-lg">主要持仓</CardTitle>
        <CardDescription>优先查看今日风险和交易容量相关的持仓。</CardDescription>
      </CardHeader>
      <CardContent>
        {positions.length > 0 ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>标的</TableHead>
                <TableHead>数量</TableHead>
                <TableHead>可用</TableHead>
                <TableHead>市值</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {positions.map((position) => (
                <TableRow key={position.id}>
                  <TableCell className="font-medium text-foreground">
                    {position.market} / {position.symbol}
                  </TableCell>
                  <TableCell>{formatMoney(position.quantity)}</TableCell>
                  <TableCell>{formatMoney(position.available_quantity)}</TableCell>
                  <TableCell>{formatMoney(position.market_value)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <EmptyState title="暂无主要持仓"
            action={
              <EmptyActionGroup label="主要持仓恢复路径">
                <Button asChild size="sm">
                  <Link href="/data/runs">同步持仓数据</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/positions">查看账户与持仓</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无主要持仓。先同步账户与持仓，再确认今天是否需要调整目标组合。
          </EmptyState>
        )}
      </CardContent>
    </Card>
  );
}

function TimelineCard({ items }: { items: DashboardTradingSummaryRead["timeline"] }) {
  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader>
        <CardTitle className="text-lg">组合事实时间线</CardTitle>
        <CardDescription>快速回看建议、检查与已发生事实的最新记录。</CardDescription>
      </CardHeader>
      <CardContent>
        {items.length > 0 ? (
          <div className="flex flex-col gap-4">
            {items.map((item) => (
              <div className="grid gap-3 border-l border-border pl-4" key={item.id}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="font-medium text-foreground">{item.title}</p>
                  <Badge variant="outline">
                    {item.status ? timelineStatusText(item.status) : timelineItemTypeText(item.item_type)}
                  </Badge>
                </div>
                <p className="text-sm leading-6 text-muted-foreground">{item.description}</p>
                <p className="text-xs text-muted-foreground">{formatDateTime(item.occurred_at)}</p>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState title="暂无组合事实记录"
            action={
              <EmptyActionGroup label="首页组合事实恢复路径">
                <Button asChild size="sm">
                  <Link href="/trading/rebalance">查看再平衡建议</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/records">查看历史记录</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无组合事件记录。先检查持仓和再平衡建议，再到历史记录与复盘核对已发生事实。
          </EmptyState>
        )}
      </CardContent>
    </Card>
  );
}

function StatusLine({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone: StatusTone;
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <p className="text-sm text-muted-foreground">{label}</p>
      <StatusPill tone={tone}>{value}</StatusPill>
    </div>
  );
}

function RiskCount({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: StatusTone;
}) {
  return (
    <div
      className={cn(
        "rounded-md border border-border bg-muted/20 p-3",
        tone === "failed" ? "border-danger/30" : null,
        tone === "degraded" ? "border-warning/30" : null,
        tone === "ok" ? "border-success/25" : null,
      )}
    >
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 text-xl font-semibold text-foreground">{value}</p>
    </div>
  );
}
