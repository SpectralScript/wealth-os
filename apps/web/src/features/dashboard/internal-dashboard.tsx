"use client";

import Link from "next/link";
import {
  ArrowRight,
  ClipboardCheck,
  Database,
  ListChecks,
  RefreshCcw,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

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
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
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
import {
  fetchDataOverview,
  fetchReviewOverview,
  fetchSettingsOverview,
  fetchTradingOverview,
} from "@/lib/api-client";
import { cn } from "@/lib/utils";
import type { DataOverviewRead } from "@/types/datahub";
import type { ReviewOverviewRead } from "@/types/review";
import type { SettingsOverviewRead } from "@/types/settings";
import type { TradingOverviewRead } from "@/types/trading";

type DashboardSnapshot = {
  trading: TradingOverviewRead | null;
  data: DataOverviewRead | null;
  settings: SettingsOverviewRead | null;
  review: ReviewOverviewRead | null;
  errors: string[];
};

type DashboardState =
  | { status: "loading"; snapshot?: undefined }
  | { status: "ready"; snapshot: DashboardSnapshot };

type PriorityItem = {
  title: string;
  description: string;
  href: string;
  tone: StatusTone;
  label: string;
  weight: number;
};

const workflowSteps = [
  {
    title: "确认数据",
    description: "行情、基础资料和数据质量先过一遍。",
    href: "/data?tab=quality",
    icon: Database,
  },
  {
    title: "检查风险",
    description: "处理预检查、阻断原因和安全开关。",
    href: "/trading?tab=risk",
    icon: ShieldCheck,
  },
  {
    title: "处理计划",
    description: "只推进通过检查且理由完整的交易计划。",
    href: "/trading?tab=plans",
    icon: ListChecks,
  },
  {
    title: "完成复盘",
    description: "把成交、判断和改进动作当天闭环。",
    href: "/reviews",
    icon: ClipboardCheck,
  },
];

function monthRange() {
  const now = new Date();
  const start = new Date(now.getFullYear(), now.getMonth(), 1);
  const end = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  return {
    start: formatDate(start),
    end: formatDate(end),
  };
}

function formatDate(date: Date) {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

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

  return new Date(value).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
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

function pickSettledValue<T>(result: PromiseSettledResult<T>) {
  return result.status === "fulfilled" ? result.value : null;
}

function pickSettledError<T>(result: PromiseSettledResult<T>, label: string) {
  if (result.status === "fulfilled") {
    return null;
  }

  return `${label}加载失败：${result.reason instanceof Error ? result.reason.message : "未知错误"}`;
}

function buildPriorityItems(snapshot: DashboardSnapshot): PriorityItem[] {
  const items: PriorityItem[] = [];
  const { trading, data, settings, review } = snapshot;

  if (settings?.summary.emergency_stop_active || trading?.summary.emergency_stop_active) {
    items.push({
      title: "交易安全门已阻断",
      description: "紧急停止处于启用状态，先处理交易保护，再继续任何执行动作。",
      href: "/settings?tab=trading-access",
      tone: "failed",
      label: "必须先处理",
      weight: 100,
    });
  }

  if ((trading?.summary.pending_risk_count ?? 0) > 0) {
    items.push({
      title: "有交易计划等待预检查",
      description: `${trading?.summary.pending_risk_count ?? 0} 个计划需要完成风控检查，检查通过后再进入人工确认。`,
      href: "/trading?tab=plans",
      tone: "degraded",
      label: "交易计划",
      weight: 80,
    });
  }

  if ((trading?.summary.warn_order_plan_count ?? 0) > 0) {
    items.push({
      title: "有预警计划需要说明",
      description: `${trading?.summary.warn_order_plan_count ?? 0} 个计划触发预警，需补充理由或主动拒绝。`,
      href: "/trading?tab=plans",
      tone: "degraded",
      label: "预警",
      weight: 75,
    });
  }

  if ((data?.summary.open_quality_issue_count ?? 0) > 0) {
    items.push({
      title: "数据质量存在待处理事项",
      description: `${data?.summary.open_quality_issue_count ?? 0} 个质量问题可能影响研究、交易或复盘口径。`,
      href: "/data?tab=quality",
      tone: "degraded",
      label: "数据",
      weight: 70,
    });
  }

  if ((settings?.summary.system_issue_count ?? 0) > 0) {
    items.push({
      title: "系统运行事项需要确认",
      description: `${settings?.summary.system_issue_count ?? 0} 个运行事项影响数据保存、备份保护或服务可用性。`,
      href: "/settings?tab=system",
      tone: "degraded",
      label: "系统",
      weight: 65,
    });
  }

  if ((review?.open_action_item_count ?? 0) > 0) {
    items.push({
      title: "复盘改进动作尚未闭环",
      description: `${review?.open_action_item_count ?? 0} 个改进动作需要跟进，避免同类问题重复出现。`,
      href: "/reviews",
      tone: "degraded",
      label: "复盘",
      weight: 55,
    });
  }

  return items.sort((left, right) => right.weight - left.weight).slice(0, 5);
}

function buildDashboardVerdict(snapshot: DashboardSnapshot) {
  const priorityItems = buildPriorityItems(snapshot);
  const hasFailed = priorityItems.some((item) => item.tone === "failed");
  const hasWarnings = priorityItems.length > 0 || snapshot.errors.length > 0;

  if (hasFailed) {
    return {
      tone: "failed" as const,
      label: "先暂停交易动作",
      description: "存在高优先级安全约束，先处理阻断项，再进入计划确认或订单执行。",
    };
  }

  if (hasWarnings) {
    return {
      tone: "degraded" as const,
      label: "先处理待办",
      description: "今天可以继续推进，但建议按优先级先处理风控、数据和复盘事项。",
    };
  }

  return {
    tone: "ok" as const,
    label: "可以按流程推进",
    description: "暂无必须立即处理的阻断项，可按数据、风险、计划、复盘顺序推进。",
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

    const [tradingResult, dataResult, settingsResult] = await Promise.allSettled([
      fetchTradingOverview(accessToken),
      fetchDataOverview(accessToken),
      fetchSettingsOverview(accessToken),
    ]);

    const trading = pickSettledValue(tradingResult);
    const data = pickSettledValue(dataResult);
    const settings = pickSettledValue(settingsResult);
    let review: ReviewOverviewRead | null = null;
    const errors = [
      pickSettledError(tradingResult, "交易数据"),
      pickSettledError(dataResult, "数据概览"),
      pickSettledError(settingsResult, "设置状态"),
    ].filter((error): error is string => Boolean(error));

    if (trading?.context.portfolio_id) {
      const range = monthRange();
      const reviewResult = await Promise.allSettled([
        fetchReviewOverview(accessToken, {
          portfolioId: trading.context.portfolio_id,
          start: range.start,
          end: range.end,
        }),
      ]);
      review = pickSettledValue(reviewResult[0]);
      const reviewError = pickSettledError(reviewResult[0], "复盘概览");
      if (reviewError) {
        errors.push(reviewError);
      }
    }

    setState({
      status: "ready",
      snapshot: {
        trading,
        data,
        settings,
        review,
        errors,
      },
    });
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

  const { snapshot } = state;
  const verdict = buildDashboardVerdict(snapshot);
  const priorityItems = buildPriorityItems(snapshot);
  const trading = snapshot.trading;
  const data = snapshot.data;
  const settings = snapshot.settings;
  const review = snapshot.review;
  const latestTimeline = trading?.timeline.slice(0, 5) ?? [];

  return (
    <section className="flex flex-col gap-6">
      <PageIntroCard
        aside={(
          <div className="flex flex-col gap-2 lg:items-end">
            <StatusPill tone={verdict.tone}>{verdict.label}</StatusPill>
            <p className="max-w-sm text-sm leading-6 text-muted-foreground lg:text-right">
              {verdict.description}
            </p>
          </div>
        )}
        description={`${user?.display_name ?? "交易者"}，这里汇总今日必须先判断的风险、数据、交易计划和复盘事项。`}
        title="今日总览"
      />

      {snapshot.errors.length > 0 ? (
        <Alert variant="destructive">
          <AlertDescription>{snapshot.errors.join("；")}</AlertDescription>
        </Alert>
      ) : null}

      <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          icon={Wallet}
          label="总权益"
          value={formatMoney(trading?.portfolio_summary?.total_equity)}
          description={`可用现金 ${formatMoney(trading?.portfolio_summary?.available_cash)}`}
          href="/trading?tab=positions"
        />
        <MetricCard
          icon={ListChecks}
          label="待处理计划"
          value={`${trading?.summary.open_order_plan_count ?? 0}`}
          description={`${trading?.summary.pending_risk_count ?? 0} 个待预检查 / ${trading?.summary.warn_order_plan_count ?? 0} 个预警`}
          href="/trading?tab=plans"
        />
        <MetricCard
          icon={Database}
          label="数据事项"
          value={`${data?.summary.open_quality_issue_count ?? 0}`}
          description={`${data?.summary.running_job_count ?? 0} 个任务运行中`}
          href="/data?tab=quality"
        />
        <MetricCard
          icon={ClipboardCheck}
          label="本期复盘"
          value={formatPercent(review?.total_return_rate)}
          description={`${review?.open_action_item_count ?? 0} 个待闭环事项`}
          href="/reviews"
        />
      </section>

      <section className="grid items-start gap-6 xl:grid-cols-[1.25fr_0.75fr]">
        <Card className="bg-card/90 shadow-panel">
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle className="text-lg">优先处理队列</CardTitle>
              <CardDescription>
                按安全、风控、数据和复盘顺序聚合今天最该先处理的事项。
              </CardDescription>
            </div>
            <Button disabled={isRefreshing} onClick={handleRefresh} size="sm" type="button" variant="outline">
              <RefreshCcw data-icon="inline-start" />
              {isRefreshing ? "刷新中" : "刷新数据"}
            </Button>
          </CardHeader>
          <CardContent>
            {priorityItems.length > 0 ? (
              <div className="flex flex-col gap-3">
                {priorityItems.map((item) => (
                  <PriorityRow item={item} key={`${item.href}-${item.title}`} />
                ))}
              </div>
            ) : (
              <EmptyState title="暂无高优先级事项">
                风控、数据、系统和复盘均无必须立即处理的事项。
              </EmptyState>
            )}
          </CardContent>
        </Card>

        <Card className="bg-card/90 shadow-panel">
          <CardHeader>
            <CardTitle className="text-lg">今日流程</CardTitle>
            <CardDescription>
              用固定顺序减少遗漏，先确认依据，再推进交易动作。
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {workflowSteps.map((step, index) => {
              const Icon = step.icon;
              return (
                <Link
                  className="group flex items-start gap-3 rounded-md border border-border bg-muted/20 p-3 transition hover:border-primary/40 hover:bg-muted/35"
                  href={step.href}
                  key={step.title}
                >
                  <span className="flex size-8 shrink-0 items-center justify-center rounded-md bg-background text-muted-foreground">
                    <Icon />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2 text-sm font-semibold text-foreground">
                      {index + 1}. {step.title}
                      <ArrowRight className="opacity-0 transition group-hover:opacity-100" />
                    </span>
                    <span className="mt-1 block text-sm leading-6 text-muted-foreground">
                      {step.description}
                    </span>
                  </span>
                </Link>
              );
            })}
          </CardContent>
        </Card>
      </section>

      <section className="grid items-start gap-6 xl:grid-cols-3">
        <TradingRiskCard trading={trading} settings={settings} />
        <DataReadinessCard data={data} />
        <ReviewCard review={review} trading={trading} />
      </section>

      <section className="grid items-start gap-6 xl:grid-cols-[0.9fr_1.1fr]">
        <PositionCard trading={trading} />
        <TimelineCard items={latestTimeline} />
      </section>
    </section>
  );
}

function DashboardSkeleton() {
  return (
    <section className="flex flex-col gap-6">
      <LoadingState>正在汇总今日总览...</LoadingState>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <Skeleton className="h-32 rounded-lg" key={item} />
        ))}
      </div>
      <div className="grid gap-6 xl:grid-cols-[1.25fr_0.75fr]">
        <Skeleton className="h-80 rounded-lg" />
        <Skeleton className="h-80 rounded-lg" />
      </div>
    </section>
  );
}

function MetricCard({
  icon: Icon,
  label,
  value,
  description,
  href,
}: {
  icon: typeof Wallet;
  label: string;
  value: string;
  description: string;
  href: string;
}) {
  return (
    <Card className="bg-card/90 shadow-panel transition hover:-translate-y-0.5 hover:border-primary/40">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between gap-3">
          <CardDescription>{label}</CardDescription>
          <Icon className="text-muted-foreground" />
        </div>
        <CardTitle className="text-3xl">{value}</CardTitle>
      </CardHeader>
      <CardContent className="flex items-center justify-between gap-3 pt-0">
        <p className="text-sm text-muted-foreground">{description}</p>
        <Button asChild size="sm" variant="ghost">
          <Link href={href}>
            查看
            <ArrowRight data-icon="inline-end" />
          </Link>
        </Button>
      </CardContent>
    </Card>
  );
}

function PriorityRow({ item }: { item: PriorityItem }) {
  return (
    <Link
      className="flex flex-col gap-3 rounded-md border border-border bg-muted/20 p-4 transition hover:border-primary/40 hover:bg-muted/35 sm:flex-row sm:items-start sm:justify-between"
      href={item.href}
    >
      <span className="min-w-0">
        <span className="flex flex-wrap items-center gap-2">
          <StatusPill tone={item.tone}>{item.label}</StatusPill>
          <span className="font-semibold text-foreground">{item.title}</span>
        </span>
        <span className="mt-2 block text-sm leading-6 text-muted-foreground">{item.description}</span>
      </span>
      <Button asChild size="sm" variant="ghost">
        <span>
          处理
          <ArrowRight data-icon="inline-end" />
        </span>
      </Button>
    </Link>
  );
}

function TradingRiskCard({
  trading,
  settings,
}: {
  trading: TradingOverviewRead | null;
  settings: SettingsOverviewRead | null;
}) {
  const emergencyStop = trading?.summary.emergency_stop_active || settings?.summary.emergency_stop_active;
  const liveTrading = trading?.summary.live_trading_enabled || settings?.summary.live_trading_enabled;
  const brokerCount = settings?.summary.broker_connection_count ?? trading?.broker_status.connections.length ?? 0;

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
          <RiskCount label="通过" tone="ok" value={trading?.risk_summary.PASS ?? 0} />
          <RiskCount label="预警" tone="degraded" value={trading?.risk_summary.WARN ?? 0} />
          <RiskCount label="阻断" tone="failed" value={trading?.risk_summary.BLOCK ?? 0} />
        </div>
      </CardContent>
    </Card>
  );
}

function DataReadinessCard({ data }: { data: DataOverviewRead | null }) {
  const rows = [
    { label: "可用项目", value: data?.summary.ready_dataset_count ?? 0, tone: "ok" as const },
    { label: "降级项目", value: data?.summary.degraded_dataset_count ?? 0, tone: "degraded" as const },
    { label: "失败项目", value: data?.summary.failed_dataset_count ?? 0, tone: "failed" as const },
    { label: "运行任务", value: data?.summary.running_job_count ?? 0, tone: "neutral" as const },
  ];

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
        <div className="flex flex-wrap gap-2">
          {data?.datasets.slice(0, 4).map((dataset) => (
            <StatusPill key={dataset.code} tone={dataStatusTone(dataset.status)}>
              {dataset.name}
            </StatusPill>
          ))}
          {data && data.datasets.length === 0 ? <Badge variant="secondary">暂无数据项目</Badge> : null}
        </div>
      </CardContent>
    </Card>
  );
}

function ReviewCard({
  review,
  trading,
}: {
  review: ReviewOverviewRead | null;
  trading: TradingOverviewRead | null;
}) {
  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader>
        <CardTitle className="text-lg">复盘闭环</CardTitle>
        <CardDescription>把结果、行为和改进动作放回流程。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <StatusLine
          label="本期收益率"
          value={formatPercent(review?.total_return_rate)}
          tone={(Number(review?.total_return_rate ?? 0) >= 0 ? "ok" : "failed")}
        />
        <StatusLine
          label="待闭环事项"
          value={`${review?.open_action_item_count ?? 0} 项`}
          tone={(review?.open_action_item_count ?? 0) > 0 ? "degraded" : "ok"}
        />
        <StatusLine
          label="今日成交"
          value={`${trading?.summary.trade_count ?? 0} 条`}
          tone={(trading?.summary.trade_count ?? 0) > 0 ? "degraded" : "neutral"}
        />
        <Separator />
        <Button asChild variant="outline">
          <Link href="/reviews">
            进入复盘
            <ArrowRight data-icon="inline-end" />
          </Link>
        </Button>
      </CardContent>
    </Card>
  );
}

function PositionCard({ trading }: { trading: TradingOverviewRead | null }) {
  const positions = trading?.positions.slice(0, 5) ?? [];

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
          <EmptyState>暂无持仓记录，或当前账户尚未同步持仓。</EmptyState>
        )}
      </CardContent>
    </Card>
  );
}

function TimelineCard({ items }: { items: TradingOverviewRead["timeline"] }) {
  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader>
        <CardTitle className="text-lg">交易事件时间线</CardTitle>
        <CardDescription>快速回看计划、检查、提交和成交的最新事件。</CardDescription>
      </CardHeader>
      <CardContent>
        {items.length > 0 ? (
          <div className="flex flex-col gap-4">
            {items.map((item) => (
              <div className="grid gap-3 border-l border-border pl-4" key={item.id}>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="font-medium text-foreground">{item.title}</p>
                  <Badge variant="outline">{item.status ?? item.item_type}</Badge>
                </div>
                <p className="text-sm leading-6 text-muted-foreground">{item.description}</p>
                <p className="text-xs text-muted-foreground">{formatDateTime(item.occurred_at)}</p>
              </div>
            ))}
          </div>
        ) : (
          <EmptyState>暂无交易事件记录。</EmptyState>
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
