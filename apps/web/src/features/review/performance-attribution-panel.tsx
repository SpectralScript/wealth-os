import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type {
  LedgerSnapshotRead,
  MistakeReviewRead,
  MonthlyReviewRead,
  PerformanceAnalyticsRead,
  PerformanceBrinsonIndustryContribution,
  PerformanceDailyRead,
  PerformanceDimensionAttribution,
  PerformanceFactorContribution,
} from "@/types/review";

import { PerformanceCurveChart } from "./performance-curve-chart";
import { formatMoney, formatPercent, mistakeSummaryText, totalRealizedPnl } from "./review-format";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints, reportNumber } from "@/features/metrics/metric-history-data";
import { ReviewMetric, ReviewSection } from "./review-workspace-frame";

export type PerformanceRange = "1M" | "3M" | "YTD" | "1Y" | "ALL";

type PerformanceAttributionPanelProps = {
  analytics: PerformanceAnalyticsRead | null;
  analyticsRange: PerformanceRange;
  performanceItems: PerformanceDailyRead[];
  monthlyReviews: MonthlyReviewRead[];
  mistakeReviews: MistakeReviewRead[];
  isReady: boolean;
  canGenerate: boolean;
  isRebuilding: boolean;
  isCapturingLedgerSnapshot: boolean;
  isAnalyticsLoading: boolean;
  ledgerSnapshots: LedgerSnapshotRead[];
  performanceRebuildDate: string;
  onAnalyticsRangeChange: (range: PerformanceRange) => void;
  onCaptureLedgerSnapshot: () => void;
  onPerformanceRebuildDateChange: (value: string) => void;
  onRebuildDaily: () => void;
  onGenerateMonthly: () => void;
};

export function PerformanceAttributionPanel({
  analytics,
  analyticsRange,
  performanceItems,
  monthlyReviews,
  mistakeReviews,
  isReady,
  canGenerate,
  isRebuilding,
  isCapturingLedgerSnapshot,
  isAnalyticsLoading,
  ledgerSnapshots,
  performanceRebuildDate,
  onAnalyticsRangeChange,
  onCaptureLedgerSnapshot,
  onPerformanceRebuildDateChange,
  onRebuildDaily,
  onGenerateMonthly,
}: PerformanceAttributionPanelProps) {
  const history: HistoryDataset | undefined = analytics ? {
    name: "组合绩效", description: "当前所选区间的账户观测", frequency: "日线",
    points: metricPoints(analytics.points, (row) => row.performance_date, (row) => ({
      cumulative: reportNumber(row.cumulative_return), benchmark: reportNumber(row.benchmark_cumulative_return),
      excess: reportNumber(row.excess_cumulative_return), daily: reportNumber(row.daily_return),
      benchmarkDaily: reportNumber(row.benchmark_daily_return), drawdown: reportNumber(row.drawdown),
      cashFlow: reportNumber(row.cash_flow),
    })),
  } : undefined;
  const dailyHistory: HistoryDataset = {
    name: "日度绩效与归因", description: "当前读取的已保存日度归因", frequency: "日线",
    points: metricPoints(performanceItems, (row) => row.performance_date, (row) => ({
      daily: reportNumber(row.return_rate), realized: reportNumber(row.realized_pnl),
      unrealized: reportNumber(row.unrealized_pnl), fee: reportNumber(row.fee),
    })),
  };
  const monthlyHistory: HistoryDataset = {
    name: "月度总结", description: "已生成的月度总结，以月份标注", frequency: "月度",
    points: metricPoints(monthlyReviews, (row) => `${row.year}-${String(row.month).padStart(2, "0")}-01`, (row) => ({
      monthly: summaryMetric(row.performance_summary.total_return_rate),
      pnl: summaryMetric(row.attribution_summary.total_pnl), fee: summaryMetric(row.attribution_summary.fee),
    })),
  };
  const latestPerformance = performanceItems[0];
  const latestInstrumentAttribution = Array.isArray(
    latestPerformance?.attribution.by_instrument,
  )
    ? latestPerformance.attribution.by_instrument.filter(isRecord)
    : [];
  const latestStrategyAttribution = Array.isArray(
    latestPerformance?.attribution.by_strategy,
  )
    ? latestPerformance.attribution.by_strategy.filter(isRecord)
    : [];
  const monthlyEmptyActions = canGenerate
    ? [
        { href: "#monthly-review-generate", label: "生成周期总结", variant: "outline" as const },
        { href: "/reviews/decisions", label: "查看交易复盘", variant: "outline" as const },
      ]
    : [
        { href: "/data/sources", label: "同步成交与资金" },
        { href: "/reviews/decisions", label: "查看交易复盘", variant: "outline" as const },
      ];
  const monthlyEmptyDescription = canGenerate
    ? "暂无周期总结。先确认日度绩效、交易复盘和错误记录完整，再生成月度总结。"
    : "暂无周期总结。先同步成交与资金并补齐交易复盘，形成日度绩效后再生成可回看的月度结论。";
  const benchmarkLabel = analytics?.benchmark_symbol
    ? `${analytics.benchmark_market ?? ""}:${analytics.benchmark_symbol}`
    : null;
  const latestLedgerSnapshot = ledgerSnapshots[0];
  const selectedLedgerSnapshot = ledgerSnapshots.find(
    (item) => item.snapshot_date === performanceRebuildDate,
  );

  return (
    <>
      <ReviewSection
        description="用现金流调整后的日收益几何链接 TWR，并与投资政策冻结的正式基准比较；下方水下曲线显示从历史高点回撤。"
        title="组合绩效曲线"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1" role="group" aria-label="绩效区间">
            {(
              [
                ["1M", "近 1 月"],
                ["3M", "近 3 月"],
                ["YTD", "今年"],
                ["1Y", "近 1 年"],
                ["ALL", "全部"],
              ] as const
            ).map(([value, label]) => (
              <Button
                aria-pressed={analyticsRange === value}
                key={value}
                onClick={() => onAnalyticsRangeChange(value)}
                size="sm"
                type="button"
                variant={analyticsRange === value ? "default" : "ghost"}
              >
                {label}
              </Button>
            ))}
          </div>
          {analytics ? (
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <StatusPill
                tone={
                  analytics.status === "ready"
                    ? "ok"
                    : analytics.status === "partial"
                      ? "degraded"
                      : "neutral"
                }
              >
                {analytics.status === "ready"
                  ? "序列完整"
                  : analytics.status === "partial"
                    ? "序列需关注"
                    : "暂无序列"}
              </StatusPill>
              <span>
                {analytics.observation_count} 个交易日 · {analytics.model_version}
              </span>
            </div>
          ) : null}
        </div>

        {analytics && analytics.points.length > 0 ? (
          <>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <ReviewMetric label="区间 TWR" value={performanceHistoryValue(history, "cumulative", "累计时间加权收益", "percent", formatPercent(analytics.twr_return))} />
              <ReviewMetric
                label="资金加权收益"
                value={formatOptionalPercent(analytics.money_weighted_return)}
              />
              <ReviewMetric
                label="年化 XIRR"
                value={formatOptionalPercent(analytics.xirr.annualized_return)}
              />
              <ReviewMetric
                label="年化收益"
                value={performanceHistoryValue(history, "cumulative", "计算年化收益的累计收益", "percent", formatOptionalPercent(analytics.annualized_return))}
              />
              <ReviewMetric
                label="年化波动"
                value={performanceHistoryValue(history, "daily", "计算年化波动的逐日收益", "percent", formatOptionalPercent(analytics.annualized_volatility), "bar")}
              />
              <ReviewMetric label="最大回撤" value={performanceHistoryValue(history, "drawdown", "逐日回撤", "percent", formatPercent(analytics.maximum_drawdown), "area")} />
              <ReviewMetric
                label={`当前回撤 · ${analytics.current_drawdown_duration_days} 天`}
                value={performanceHistoryValue(history, "drawdown", "逐日回撤", "percent", formatPercent(analytics.current_drawdown), "area")}
              />
              <ReviewMetric
                label="最大回撤恢复"
                value={
                  analytics.drawdown_recovery_days === null
                    ? analytics.maximum_drawdown === "0E-8" ||
                      Number(analytics.maximum_drawdown) === 0
                      ? "—"
                      : "尚未恢复"
                    : `${analytics.drawdown_recovery_days} 天`
                }
              />
              <ReviewMetric
                label={benchmarkLabel ? `${benchmarkLabel} 收益` : "基准收益"}
                value={performanceHistoryValue(history, "benchmark", "基准累计收益", "percent", formatOptionalPercent(analytics.benchmark_return))}
              />
              <ReviewMetric
                label="区间超额收益"
                value={performanceHistoryValue(history, "excess", "累计超额收益", "percent", formatOptionalPercent(analytics.excess_return))}
              />
              <ReviewMetric
                label="跟踪误差"
                value={performanceHistoryValue(history, "daily", "计算跟踪误差的逐日收益", "percent", formatOptionalPercent(analytics.tracking_error), undefined, { key: "benchmarkDaily", label: "基准逐日收益", unit: "percent" })}
              />
            </div>
            <div className="overflow-hidden rounded-lg border border-border/70 bg-background px-1 py-2 sm:px-3">
              <PerformanceCurveChart
                benchmarkLabel={benchmarkLabel}
                points={analytics.points}
              />
            </div>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              <ReviewMetric
                label="区间外部净现金流"
                value={performanceHistoryValue(history, "cashFlow", "逐日外部净现金流", "money", formatMoney(analytics.net_external_cash_flow), "bar")}
              />
              <ReviewMetric
                label="上涨日占比"
                value={performanceHistoryValue(history, "daily", "计算上涨日占比的逐日收益", "percent", formatOptionalPercent(analytics.positive_day_ratio), "bar")}
              />
              <ReviewMetric
                label="最佳 / 最差单日"
                value={performanceHistoryValue(history, "daily", "逐日收益", "percent", `${formatOptionalPercent(analytics.best_day_return)} / ${formatOptionalPercent(analytics.worst_day_return)}`, "bar")}
              />
              <ReviewMetric
                label="前 5 上涨日集中度"
                value={performanceHistoryValue(history, "daily", "计算涨幅集中度的逐日收益", "percent", formatOptionalPercent(analytics.top_5_positive_return_concentration), "bar")}
              />
            </div>
            <XirrEvidence analytics={analytics} />
            <MonthlyReturnMatrix analytics={analytics} />
            <RangePnlAttribution analytics={analytics} />
            <BrinsonAttribution analytics={analytics} />
            <FactorReturnAttribution analytics={analytics} />
            {analytics.findings.length > 0 ? (
              <div className="rounded-lg border border-warning/30 bg-warning/5 p-3 text-sm text-foreground">
                <p className="font-medium">数据完整性提示</p>
                <ul className="mt-1 grid list-disc gap-1 pl-5 text-xs text-muted-foreground">
                  {analytics.findings.map((finding) => (
                    <li key={finding}>{finding}</li>
                  ))}
                </ul>
              </div>
            ) : null}
            <p className="text-xs text-muted-foreground">
              TWR 按已对账日收益几何链接；Modified Dietz 保留日期中点兼容口径。XIRR
              使用期初/期末估值和外部资金流真实时间求年化收益，旧流水缺少时间时会明确降级为中点估计。基准按当前区间结束日有效的投资政策版本回看，缺失行情不做前值填充。
            </p>
          </>
        ) : isAnalyticsLoading ? (
          <p className="py-12 text-center text-sm text-muted-foreground">正在计算绩效时间序列…</p>
        ) : (
          <EmptyState
            actionsLabel="绩效曲线恢复路径"
            actionItems={[
              { href: "/data/sources", label: "补齐收盘行情与账本" },
              { href: "/portfolio/targets", label: "配置投资政策基准" },
            ]}
            title="暂无可用绩效曲线"
          >
            先连续生成已对账的日度绩效；需要相对收益时，再在投资政策中配置具有永久证券身份的基准。
          </EmptyState>
        )}
      </ReviewSection>

      <ReviewSection
        description="区分收益率、盈亏金额、现金流和费用，让绩效结果可解释、可对账。"
        title="绩效归因"
      >
        <div className="grid gap-4 rounded-lg border border-border/70 bg-surface p-4 lg:grid-cols-[1fr_auto]">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="text-sm font-semibold text-foreground">账本快照与历史恢复</h4>
              <StatusPill tone={latestLedgerSnapshot ? "ok" : "degraded"}>
                {latestLedgerSnapshot ? "快照可用" : "今日尚未冻结"}
              </StatusPill>
            </div>
            <p className="mt-2 text-xs leading-5 text-muted-foreground">
              {latestLedgerSnapshot
                ? `${latestLedgerSnapshot.snapshot_date} · 第 ${latestLedgerSnapshot.generation} 代 · ${latestLedgerSnapshot.account_count} 个账户 / ${latestLedgerSnapshot.position_count} 个持仓 / ${latestLedgerSnapshot.lot_count} 个批次 / ${latestLedgerSnapshot.fx_rate_count} 组 FX`
                : "收盘后先冻结账户、持仓、FIFO 批次与正式 FX；历史绩效只读取同日不可变快照，不使用当前状态回填。"}
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              {selectedLedgerSnapshot
                ? `所选日期已有第 ${selectedLedgerSnapshot.generation} 代快照，可以安全重建。`
                : "所选日期没有快照时，系统会拒绝历史重建并保留原有绩效。"}
            </p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <Button
              disabled={isCapturingLedgerSnapshot}
              onClick={onCaptureLedgerSnapshot}
              type="button"
              variant="outline"
            >
              {isCapturingLedgerSnapshot ? "正在冻结账本…" : "冻结今日账本"}
            </Button>
            <Field className="gap-1">
              <FieldLabel htmlFor="performance-rebuild-date">绩效日期</FieldLabel>
              <DatePicker
                aria-label="绩效重建日期"
                className="w-full sm:w-[150px]"
                id="performance-rebuild-date"
                onChange={onPerformanceRebuildDateChange}
                value={performanceRebuildDate}
              />
            </Field>
            <Button
              disabled={isRebuilding || !performanceRebuildDate}
              onClick={onRebuildDaily}
              type="button"
              variant="outline"
            >
              {isRebuilding ? "正在重建绩效…" : "重建所选日期绩效"}
            </Button>
          </div>
        </div>
        {latestPerformance ? (
          <>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
              <ReviewMetric label="最近日收益率" value={performanceHistoryValue(dailyHistory, "daily", "逐日收益率", "percent", formatPercent(latestPerformance.return_rate), "bar")} />
              <ReviewMetric label="卖出实现（日初基准）" value={performanceHistoryValue(dailyHistory, "realized", "逐日卖出实现盈亏", "money", formatMoney(latestPerformance.realized_pnl), "bar")} />
              <ReviewMetric label="累计卖出实现" value={performanceHistoryValue(dailyHistory, "realized", "累计值对应的逐日卖出实现盈亏", "money", formatMoney(totalRealizedPnl(performanceItems)), "bar")} />
              <ReviewMetric label="持仓与交易浮动" value={performanceHistoryValue(dailyHistory, "unrealized", "逐日持仓与交易浮动", "money", formatMoney(latestPerformance.unrealized_pnl), "bar")} />
              <ReviewMetric label="费用" value={performanceHistoryValue(dailyHistory, "fee", "逐日交易费用", "money", formatMoney(latestPerformance.fee), "bar")} />
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
              <StatusPill tone={latestPerformance.status === "ready" ? "ok" : "degraded"}>
                {latestPerformance.status === "ready"
                  ? "账本已对账"
                  : latestPerformance.status || "历史记录"}
              </StatusPill>
              <span>
                {latestPerformance.model_version || "manual-v0"} · 第{" "}
                {latestPerformance.generation || 1} 代 · 输入哈希{" "}
                {String(latestPerformance.input_hash ?? "").slice(0, 12) || "未记录"}…
              </span>
              <StatusPill
                tone={latestPerformance.dataset_snapshot_id ? "ok" : "degraded"}
              >
                {latestPerformance.dataset_snapshot_id
                  ? `治理快照 ${latestPerformance.dataset_snapshot_id.slice(0, 8)}`
                  : "缺少治理快照（仅保留历史记录）"}
              </StatusPill>
            </div>
            {latestInstrumentAttribution.length > 0 ? (
              <div className="overflow-x-auto">
                <Table className="min-w-[720px]">
                  <TableHeader>
                    <TableRow>
                      <TableHead>标的归因</TableHead>
                      <TableHead>期初 → 期末数量</TableHead>
                      <TableHead>前收 → 今收</TableHead>
                      <TableHead>净盈亏</TableHead>
                      <TableHead>费用</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {latestInstrumentAttribution.map((row) => (
                      <TableRow key={String(row.instrument_id)}>
                        <TableCell>
                          <p className="font-medium text-foreground">
                            {String(row.symbol ?? row.instrument_id)}
                          </p>
                          <p className="text-xs text-muted-foreground">
                            {String(row.market ?? "未知市场")} ·{" "}
                            {String(row.industry ?? "未分类")}
                          </p>
                        </TableCell>
                        <TableCell>
                          {String(row.beginning_quantity ?? 0)} →{" "}
                          {String(row.ending_quantity ?? 0)}
                        </TableCell>
                        <TableCell>
                          {formatMoney(String(row.previous_close ?? 0))} →{" "}
                          {formatMoney(String(row.ending_close ?? 0))}
                        </TableCell>
                        <TableCell>{formatMoney(String(row.net_pnl ?? 0))}</TableCell>
                        <TableCell>{formatMoney(String(row.fee ?? 0))}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            ) : null}
            {latestStrategyAttribution.length > 0 ? (
              <div className="overflow-x-auto">
                <Table className="min-w-[520px]">
                  <TableHeader>
                    <TableRow>
                      <TableHead>策略与持仓来源</TableHead>
                      <TableHead>净盈亏</TableHead>
                      <TableHead>当日关联成交</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {latestStrategyAttribution.map((row) => (
                      <TableRow key={String(row.source)}>
                        <TableCell>{performanceSourceLabel(String(row.source))}</TableCell>
                        <TableCell>{formatMoney(String(row.net_pnl ?? 0))}</TableCell>
                        <TableCell>
                          {Array.isArray(row.trade_ids) ? row.trade_ids.length : 0} 笔
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            ) : null}
          </>
        ) : (
          <EmptyState
            actionsLabel="绩效归因恢复路径"
            actionItems={[
              { href: "/data/sources", label: "同步成交与资金" },
              { href: "/reviews/decisions", label: "查看交易复盘" },
            ]}
            title="暂无绩效归因数据"
          >
            暂无绩效归因数据。先同步成交、资金和费用，再回到交易复盘核对收益来源。
          </EmptyState>
        )}
      </ReviewSection>

      <ReviewSection title="日度绩效明细">
        {performanceItems.length === 0 && isReady ? (
          <EmptyState
            actionsLabel="日度绩效恢复路径"
            actionItems={[
              { href: "/data/sources", label: "同步成交与资金" },
              { href: "/reviews/periodic", label: "查看每日复盘" },
            ]}
            title="暂无日度绩效"
          >
            暂无日度绩效。先同步成交与资金形成权益曲线，再用每日复盘解释单日波动。
          </EmptyState>
        ) : (
          <Table className="min-w-[760px]">
            <TableHeader>
              <TableRow>
                <TableHead>日期</TableHead>
                <TableHead>收益率</TableHead>
                <TableHead>期初权益</TableHead>
                <TableHead>期末权益</TableHead>
                <TableHead>已实现</TableHead>
                <TableHead>未实现</TableHead>
                <TableHead>费用</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {performanceItems.map((item) => (
                <TableRow key={item.id}>
                  <TableCell>{item.performance_date}</TableCell>
                  <TableCell>{formatPercent(item.return_rate)}</TableCell>
                  <TableCell>{formatMoney(item.beginning_equity)}</TableCell>
                  <TableCell>{formatMoney(item.ending_equity)}</TableCell>
                  <TableCell>{formatMoney(item.realized_pnl)}</TableCell>
                  <TableCell>{formatMoney(item.unrealized_pnl)}</TableCell>
                  <TableCell>{formatMoney(item.fee)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </ReviewSection>

      <ReviewSection
        description="汇总月度绩效、错误数量和改进事项，形成可回看的周期结论。"
        title="周期总结"
      >
        <Button
          className="self-start"
          disabled={!canGenerate}
          id="monthly-review-generate"
          onClick={onGenerateMonthly}
          type="button"
        >
          生成周期总结
        </Button>
        {monthlyReviews.length === 0 && isReady ? (
          <EmptyState
            actionsLabel="周期总结恢复路径"
            actionItems={monthlyEmptyActions}
            title="暂无周期总结"
          >
            {monthlyEmptyDescription}
          </EmptyState>
        ) : (
          <div className="grid gap-3">
            {monthlyReviews.map((review) => (
              <Card variant="flat" key={review.id}>
                <CardContent className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h4 className="text-sm font-semibold text-foreground">{`${review.year} 年 ${review.month} 月`}</h4>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {`交易日 ${String(review.performance_summary.trading_days ?? 0)} 天 / 错误 ${mistakeCount(review)} 项`}
                      </p>
                    </div>
                    <StatusPill tone="ok">已生成</StatusPill>
                  </div>
                  <div className="mt-4 grid gap-3 text-sm md:grid-cols-3">
                    <ReviewMetric label="周期收益率" value={performanceHistoryValue(monthlyHistory, "monthly", "月度收益率", "percent", optionalSummary(review.performance_summary.total_return_rate, formatPercent), "bar")} />
                    <ReviewMetric label="周期盈亏" value={performanceHistoryValue(monthlyHistory, "pnl", "月度盈亏", "money", optionalSummary(review.attribution_summary.total_pnl, formatMoney), "bar")} />
                    <ReviewMetric label="交易费用" value={performanceHistoryValue(monthlyHistory, "fee", "月度交易费用", "money", optionalSummary(review.attribution_summary.fee, formatMoney), "bar")} />
                  </div>
                  <p className="mt-3 text-xs text-muted-foreground">
                    错误分布：{mistakeSummaryText(review.mistake_summary)}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
        <p className="text-xs text-muted-foreground">
          本期已纳入 {mistakeReviews.length} 条错误记录。
        </p>
      </ReviewSection>
    </>
  );
}

function summaryMetric(value: unknown) {
  return typeof value === "number" || typeof value === "string" ? reportNumber(value) : null;
}

function optionalSummary(value: unknown, format: (value: string) => string) {
  const numeric = summaryMetric(value);
  return numeric === null ? "—" : format(String(numeric));
}

function performanceHistoryValue(
  history: HistoryDataset | undefined, key: string, label: string, unit: HistoryMetric["unit"],
  value: string, chart?: HistoryMetric["chart"], comparison?: HistoryMetric,
) {
  return <MetricHistoryButton subject={history} metric={{ key, label, unit, chart }} comparison={comparison}>{value}</MetricHistoryButton>;
}

function XirrEvidence({ analytics }: { analytics: PerformanceAnalyticsRead }) {
  const xirr = analytics.xirr;
  const statusLabel: Record<typeof xirr.status, string> = {
    ready: "日内时间完整",
    estimated: "包含时间估计",
    insufficient: "证据不足",
    no_solution: "无唯一解",
    multiple_solutions: "存在多解",
    empty: "暂无数据",
  };
  const statusTone =
    xirr.status === "ready"
      ? "ok"
      : xirr.status === "estimated"
        ? "degraded"
        : "neutral";
  const displayedCashFlows = xirr.cash_flows.slice(-12);
  return (
    <section
      aria-labelledby="performance-xirr-title"
      className="rounded-lg border border-border/70 bg-background p-3"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold" id="performance-xirr-title">
            XIRR 现金流证据
          </h3>
          <p className="mt-1 text-xs leading-5 text-muted-foreground">
            {xirr.external_cash_flow_count} 笔外部资金流 · {xirr.precise_time_count} 笔真实时间 ·{" "}
            {xirr.assumed_time_count} 笔中点估计 · 区间 {Number(xirr.period_days).toFixed(1)} 天
          </p>
        </div>
        <StatusPill tone={statusTone}>{statusLabel[xirr.status]}</StatusPill>
      </div>

      {displayedCashFlows.length > 0 ? (
        <div className="mt-3 overflow-x-auto">
          <Table aria-label="XIRR 现金流证据">
            <TableHeader>
              <TableRow>
                <TableHead>时间</TableHead>
                <TableHead>事件</TableHead>
                <TableHead>本位币现金流</TableHead>
                <TableHead>时间证据</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {displayedCashFlows.map((cashFlow) => (
                <TableRow
                  key={`${cashFlow.event_type}-${cashFlow.movement_id ?? cashFlow.occurred_at}`}
                >
                  <TableCell className="whitespace-nowrap text-xs">
                    {formatXirrDateTime(cashFlow.occurred_at)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-xs">
                    {xirrEventLabel(cashFlow.event_type, cashFlow.movement_type)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap font-mono text-xs">
                    {formatMoney(cashFlow.amount_base)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-xs text-muted-foreground">
                    {cashFlow.timing_source === "occurred_at"
                      ? "真实发生时间"
                      : cashFlow.timing_source === "date_midpoint_assumption"
                        ? "日期中点估计"
                        : "估值边界"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {xirr.cash_flows.length > displayedCashFlows.length ? (
            <p className="mt-2 text-xs text-muted-foreground">
              当前展示最近 {displayedCashFlows.length} 条，API 保留完整现金流证据。
            </p>
          ) : null}
        </div>
      ) : null}

      {xirr.findings.length > 0 ? (
        <ul className="mt-3 grid list-disc gap-1 pl-5 text-xs leading-5 text-muted-foreground">
          {xirr.findings.map((finding) => (
            <li key={finding}>{finding}</li>
          ))}
        </ul>
      ) : null}
      <p className="mt-3 text-xs leading-5 text-muted-foreground">
        XIRR 是按实际间隔求解的年化资金加权收益。外币流水使用当日冻结收盘 FX
        时会单独标记，不把日终汇率冒充盘中成交汇率；多解时系统拒绝选择“看起来更好”的结果。
      </p>
    </section>
  );
}

function xirrEventLabel(eventType: string, movementType: string | null) {
  if (eventType === "opening_valuation") {
    return "期初估值";
  }
  if (eventType === "closing_valuation") {
    return "期末估值";
  }
  const labels: Record<string, string> = {
    deposit: "入金",
    withdrawal: "出金",
    historical_deposit: "历史入金",
    historical_withdrawal: "历史出金",
  };
  return labels[movementType ?? ""] ?? "外部资金流";
}

function formatXirrDateTime(value: string) {
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Shanghai",
  }).format(new Date(value));
}

function RangePnlAttribution({ analytics }: { analytics: PerformanceAnalyticsRead }) {
  if (
    analytics.market_attribution.length === 0 &&
    analytics.industry_attribution.length === 0 &&
    analytics.currency_attribution.length === 0
  ) {
    return null;
  }

  return (
    <div className="rounded-lg border border-border/70 bg-background p-4">
      <div>
        <h4 className="text-sm font-semibold text-foreground">区间盈亏归因</h4>
        <p className="mt-1 text-xs leading-5 text-muted-foreground">
          按每日不可变账本的净盈亏加总；币种维度同时纳入证券盈亏与现金汇兑损益，条形长度表示该维度占区间绝对盈亏活动的比例。
        </p>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <DimensionAttributionList items={analytics.market_attribution} title="按市场" />
        <DimensionAttributionList items={analytics.industry_attribution} title="按行业" />
        <DimensionAttributionList items={analytics.currency_attribution} title="按币种" />
      </div>
      <p className="mt-3 text-xs text-muted-foreground">
        这是可加总的金额归因，不是 Brinson
        或因子收益归因；市场与行业仅解释证券盈亏，币种维度负责与包含现金汇兑损益的组合总盈亏对账。
      </p>
    </div>
  );
}

function BrinsonAttribution({
  analytics,
}: {
  analytics: PerformanceAnalyticsRead;
}) {
  const attribution = analytics.brinson_attribution;
  if (
    attribution.status === "empty" ||
    attribution.status === "not_configured"
  ) {
    return (
      <EmptyState
        actionsLabel="Brinson 归因恢复路径"
        actionItems={[
          { href: "/portfolio/targets", label: "配置正式绩效基准" },
          {
            href: "/data/assets",
            label: "检查指数权重",
            variant: "outline",
          },
        ]}
        title="尚未启用 Brinson 主动收益归因"
      >
        先在投资政策中配置正式基准，再同步同源指数权重、复权行情和行业分类；证据齐备后系统自动解释主动收益。
      </EmptyState>
    );
  }
  if (attribution.status === "insufficient") {
    return (
      <EmptyState
        actionsLabel="Brinson 归因恢复路径"
        actionItems={[
          { href: "/data/assets", label: "检查指数权重与分类" },
          {
            href: "/data/sources",
            label: "检查行情任务",
            variant: "outline",
          },
        ]}
        title="Brinson 归因证据不足"
      >
        {attribution.findings[0] ??
          "指数权重、复权行情、正式行业分类或组合期初权重没有形成共同区间。"}
      </EmptyState>
    );
  }

  const statusLabel =
    attribution.status === "ready" ? "主动收益已对账" : "主动收益部分覆盖";
  const statusTone = attribution.status === "ready" ? "ok" : "degraded";

  return (
    <Card>
      <CardHeader className="gap-3 p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="text-base">Brinson 主动收益归因</CardTitle>
            <CardDescription className="mt-1 max-w-3xl text-xs leading-5">
              以每日实际期初行业权重对比 {attribution.benchmark_symbol ?? "正式基准"}，
              将主动收益拆为配置、选择与交互效应，并通过 Carino 链接对账整个区间。
            </CardDescription>
          </div>
          <StatusPill tone={statusTone}>{statusLabel}</StatusPill>
        </div>
        <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
          <span>
            {attribution.covered_observation_count} /{" "}
            {attribution.observation_count} 个交易日
          </span>
          <span>·</span>
          <span>{attribution.classification_scheme}</span>
          <span>·</span>
          <span>{attribution.model_version}</span>
        </div>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
          <ReviewMetric
            label="区间主动收益"
            value={formatOptionalPercent(attribution.active_return)}
          />
          <ReviewMetric
            label="配置效应"
            value={formatOptionalPercent(attribution.allocation_effect)}
          />
          <ReviewMetric
            label="选择效应"
            value={formatOptionalPercent(attribution.selection_effect)}
          />
          <ReviewMetric
            label="交互效应"
            value={formatOptionalPercent(attribution.interaction_effect)}
          />
          <ReviewMetric
            label="未解释主动收益"
            value={formatOptionalPercent(attribution.residual_effect)}
          />
          <ReviewMetric
            label="交易日覆盖率"
            value={formatPercent(attribution.coverage_ratio)}
          />
        </div>
        <BrinsonIndustryTable items={attribution.industry_contributions} />
        {attribution.findings.length > 0 ? (
          <Alert>
            <AlertTitle>Brinson 归因覆盖提示</AlertTitle>
            <AlertDescription>
              <ul className="grid list-disc gap-1 pl-4 text-xs text-muted-foreground">
                {attribution.findings.map((finding) => (
                  <li key={finding}>{finding}</li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        ) : null}
        <p className="text-xs leading-5 text-muted-foreground">
          配置效应回答“行业配多或配少是否有效”，选择效应回答“行业内选股是否有效”，交互效应表示两者同时偏离基准的影响。未覆盖交易日、费用、现金与估值边界进入未解释主动收益，不会被包装成选股能力。
        </p>
      </CardContent>
    </Card>
  );
}

function BrinsonIndustryTable({
  items,
}: {
  items: PerformanceBrinsonIndustryContribution[];
}) {
  if (items.length === 0) {
    return (
      <p className="text-xs leading-5 text-muted-foreground">
        当前共同区间没有可展示的行业主动收益贡献。
      </p>
    );
  }
  return (
    <div className="overflow-x-auto">
      <Table aria-label="Brinson 行业主动收益贡献">
        <TableHeader>
          <TableRow>
            <TableHead>行业</TableHead>
            <TableHead className="text-right">配置</TableHead>
            <TableHead className="text-right">选择</TableHead>
            <TableHead className="text-right">交互</TableHead>
            <TableHead className="text-right">合计</TableHead>
            <TableHead className="text-right">覆盖日</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {items.map((item) => (
            <TableRow key={item.industry}>
              <TableCell className="whitespace-nowrap font-medium">
                {item.industry}
              </TableCell>
              <TableCell className="whitespace-nowrap text-right font-mono text-xs">
                {formatPercent(item.allocation_effect)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-right font-mono text-xs">
                {formatPercent(item.selection_effect)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-right font-mono text-xs">
                {formatPercent(item.interaction_effect)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-right font-mono text-xs font-semibold">
                {formatPercent(item.total_effect)}
              </TableCell>
              <TableCell className="whitespace-nowrap text-right text-xs text-muted-foreground">
                {item.observation_count}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function FactorReturnAttribution({
  analytics,
}: {
  analytics: PerformanceAnalyticsRead;
}) {
  const attribution = analytics.factor_attribution;
  if (
    attribution.status === "empty" ||
    attribution.status === "not_configured"
  ) {
    return (
      <EmptyState
        actionsLabel="因子归因恢复路径"
        actionItems={[
          { href: "/quant/experiments", label: "发布研究因子模型" },
          {
            href: "/decisions/proposals",
            label: "配置因子风险预算",
            variant: "outline",
          },
        ]}
        title="尚未启用持有期因子归因"
      >
        先发布具有历史因子收益的研究模型，并在对应风险预算中启用；系统随后按实际期初持仓和冻结模型解释区间收益。
      </EmptyState>
    );
  }
  if (attribution.status === "insufficient") {
    return (
      <EmptyState
        actionsLabel="因子归因恢复路径"
        actionItems={[
          { href: "/quant/experiments", label: "检查因子历史" },
          {
            href: "/decisions/proposals",
            label: "检查风险预算",
            variant: "outline",
          },
        ]}
        title="因子归因覆盖不足"
      >
        {attribution.findings[0] ??
          "日度绩效、因子收益或期初持仓载荷没有形成可核验的共同区间。"}
      </EmptyState>
    );
  }

  const statusLabel =
    attribution.status === "ready" ? "归因已对账" : "归因部分覆盖";
  const statusTone = attribution.status === "ready" ? "ok" : "degraded";

  return (
    <Card>
      <CardHeader className="gap-3 p-4 sm:p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="text-base">持有期因子归因</CardTitle>
            <CardDescription className="mt-1 max-w-3xl text-xs leading-5">
              使用每日实际期初持仓、发布版因子、行业及国家/基本面控制收益执行
              Carino 几何链接；全部解释项严格对账到区间 TWR。
            </CardDescription>
          </div>
          <StatusPill tone={statusTone}>{statusLabel}</StatusPill>
        </div>
        <div className="flex flex-wrap gap-2 text-xs text-muted-foreground">
          <span>
            {attribution.covered_observation_count} /{" "}
            {attribution.observation_count} 个交易日
          </span>
          <span>·</span>
          <span>{attribution.model_version}</span>
          {attribution.model_releases
            .filter((release) => release.used)
            .map((release) => (
              <span
                key={release.id}
                title={`${release.name} · ${release.source_hash}`}
              >
                · {release.name} {release.version}
              </span>
            ))}
        </div>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <ReviewMetric
            label="归因对账收益"
            value={formatOptionalPercent(attribution.total_linked_return)}
          />
          <ReviewMetric
            label="交易日覆盖率"
            value={formatPercent(attribution.coverage_ratio)}
          />
          <ReviewMetric
            label="期初资产覆盖率"
            value={formatOptionalPercent(
              attribution.average_instrument_coverage_ratio,
            )}
          />
          <ReviewMetric
            label="未解释收益"
            value={formatOptionalPercent(attribution.residual_contribution)}
          />
        </div>
        <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-4">
          <ReturnContributionList
            items={attribution.factor_contributions}
            title="风格与自研因子"
          />
          <ReturnContributionList
            items={attribution.industry_contributions}
            title="行业效应"
          />
          <ReturnContributionList
            items={attribution.categorical_control_contributions ?? []}
            title="国家与基本面控制"
          />
          <div>
            <h5 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              截距与未解释项
            </h5>
            <dl className="mt-3 grid gap-3">
              <div className="flex items-center justify-between gap-3 text-sm">
                <dt className="text-muted-foreground">截距贡献</dt>
                <dd className="font-semibold text-foreground">
                  {formatOptionalPercent(attribution.intercept_contribution)}
                </dd>
              </div>
              <div className="flex items-start justify-between gap-3 text-sm">
                <dt>
                  <p className="text-muted-foreground">未解释收益</p>
                  <p className="mt-1 max-w-56 text-xs leading-4 text-muted-foreground">
                    包含特异收益、交易时点、费用、汇兑和未覆盖证券；不是可投资因子。
                  </p>
                </dt>
                <dd className="font-semibold text-foreground">
                  {formatOptionalPercent(attribution.residual_contribution)}
                </dd>
              </div>
            </dl>
          </div>
        </div>
        {attribution.findings.length > 0 ? (
          <Alert>
            <AlertTitle>因子归因覆盖提示</AlertTitle>
            <AlertDescription>
              <ul className="grid list-disc gap-1 pl-4 text-xs text-muted-foreground">
                {attribution.findings.map((finding) => (
                  <li key={finding}>{finding}</li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        ) : null}
        <p className="text-xs leading-5 text-muted-foreground">
          这是基于不可变发布版本的事后解释，不代表这些因子在历史决策当日已经发布，也不替代资产账本金额归因、压力测试或未来收益预测。
        </p>
      </CardContent>
    </Card>
  );
}

function ReturnContributionList({
  items,
  title,
}: {
  items: PerformanceFactorContribution[];
  title: string;
}) {
  return (
    <div>
      <h5 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        {title}
      </h5>
      {items.length > 0 ? (
        <div className="mt-3 grid gap-3">
          {items.map((item) => {
            const activityShare = Math.max(
              0,
              Math.min(100, Number(item.activity_share ?? 0) * 100),
            );
            const contribution = Number(item.return_contribution);
            const barClass =
              contribution > 0
                ? "bg-success/70"
                : contribution < 0
                  ? "bg-destructive/70"
                  : "bg-muted-foreground/40";

            return (
              <div className="grid gap-1.5" key={item.code}>
                <div className="flex items-start justify-between gap-3 text-sm">
                  <div>
                    <p className="font-medium text-foreground">{item.name}</p>
                    <p className="text-xs text-muted-foreground">
                      {item.observation_count} 个覆盖日 · 活动占比{" "}
                      {formatOptionalPercent(item.activity_share)}
                    </p>
                  </div>
                  <p className="font-semibold text-foreground">
                    {formatPercent(item.return_contribution)}
                  </p>
                </div>
                <div
                  aria-label={`${item.name} 因子归因活动占比`}
                  aria-valuemax={100}
                  aria-valuemin={0}
                  aria-valuenow={activityShare}
                  className="h-1.5 overflow-hidden rounded-full bg-muted"
                  role="meter"
                >
                  <div
                    className={`h-full rounded-full ${barClass}`}
                    style={{ width: `${activityShare}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <p className="mt-3 text-xs leading-5 text-muted-foreground">
          当前共同区间没有可展示的{title}贡献。
        </p>
      )}
    </div>
  );
}

function DimensionAttributionList({
  items,
  title,
}: {
  items: PerformanceDimensionAttribution[];
  title: string;
}) {
  return (
    <div className="rounded-lg border border-border/60 bg-surface p-3">
      <h5 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        {title}
      </h5>
      <div className="mt-3 grid gap-3">
        {items.map((item) => {
          const share = Math.max(
            0,
            Math.min(100, Number(item.gross_pnl_share ?? 0) * 100),
          );
          const netPnl = Number(item.net_pnl);
          const barClass =
            netPnl > 0
              ? "bg-success/70"
              : netPnl < 0
                ? "bg-destructive/70"
                : "bg-muted-foreground/40";
          const valueClass =
            netPnl > 0
              ? "font-semibold text-success"
              : netPnl < 0
                ? "font-semibold text-destructive"
                : "font-semibold text-foreground";

          return (
            <div className="grid gap-1.5" key={item.key}>
              <div className="flex items-start justify-between gap-3 text-sm">
                <div>
                  <p className="font-medium text-foreground">{item.key}</p>
                  <p className="text-xs text-muted-foreground">
                    {item.instrument_count} 个标的 · {item.observation_count} 个交易日
                    {Number(item.fee) !== 0 ? ` · 费用 ${formatMoney(item.fee)}` : ""}
                  </p>
                </div>
                <div className="text-right">
                  <p className={valueClass}>{formatMoney(item.net_pnl)}</p>
                  <p className="text-xs text-muted-foreground">
                    活动占比 {formatOptionalPercent(item.gross_pnl_share)}
                  </p>
                </div>
              </div>
              <div
                aria-label={`${item.key} 绝对盈亏活动占比`}
                aria-valuemax={100}
                aria-valuemin={0}
                aria-valuenow={share}
                className="h-1.5 overflow-hidden rounded-full bg-muted"
                role="meter"
              >
                <div
                  className={`h-full rounded-full ${barClass}`}
                  style={{ width: `${share}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function MonthlyReturnMatrix({ analytics }: { analytics: PerformanceAnalyticsRead }) {
  const years = [...new Set(analytics.monthly_returns.map((item) => item.year))].sort(
    (left, right) => right - left,
  );
  const values = new Map(
    analytics.monthly_returns.map((item) => [`${item.year}-${item.month}`, item]),
  );

  if (years.length === 0) {
    return null;
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-border/70 bg-background">
      <div className="border-b border-border/70 px-4 py-3">
        <h4 className="text-sm font-semibold text-foreground">月度收益矩阵</h4>
        <p className="mt-1 text-xs text-muted-foreground">
          每月按已对账日收益几何链接；当月尚未结束时显示月度累计值。
        </p>
      </div>
      <Table aria-label="月度收益矩阵" className="min-w-[860px]">
        <TableHeader>
          <TableRow>
            <TableHead>年份</TableHead>
            {Array.from({ length: 12 }, (_, index) => (
              <TableHead className="text-center" key={index + 1}>
                {index + 1} 月
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {years.map((year) => (
            <TableRow key={year}>
              <TableCell className="font-medium">{year}</TableCell>
              {Array.from({ length: 12 }, (_, index) => {
                const item = values.get(`${year}-${index + 1}`);
                return (
                  <TableCell className="p-1 text-center" key={index + 1}>
                    {item ? (
                      <span
                        className={`inline-flex min-w-14 justify-center rounded-md px-2 py-1 text-xs font-medium ${monthlyReturnClass(item.return_rate)}`}
                        title={`${item.observation_count} 个交易日，净盈亏 ${formatMoney(item.net_pnl)}`}
                      >
                        {formatPercent(item.return_rate)}
                      </span>
                    ) : (
                      <span className="text-xs text-muted-foreground">—</span>
                    )}
                  </TableCell>
                );
              })}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function mistakeCount(review: MonthlyReviewRead) {
  return Object.values(review.mistake_summary as Record<string, unknown>).reduce<number>((sum, value) => {
    if (typeof value === "number") {
      return sum + value;
    }
    if (typeof value === "string") {
      return sum + Number(value || 0);
    }
    return sum;
  }, 0);
}

function monthlyReturnClass(value: string) {
  const numericValue = Number(value);
  if (numericValue > 0) {
    return "bg-success/10 text-success";
  }
  if (numericValue < 0) {
    return "bg-destructive/10 text-destructive";
  }
  return "bg-muted text-muted-foreground";
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function formatOptionalPercent(value: string | null) {
  return value === null ? "—" : formatPercent(value);
}

function performanceSourceLabel(source: string) {
  if (source.startsWith("strategy:")) {
    return source.slice("strategy:".length).replace("@", " · ");
  }
  if (source.startsWith("unassigned_import:")) {
    return "迁移持仓（未分配）";
  }
  if (source.startsWith("unassigned_position:")) {
    return "同步持仓（未分配）";
  }
  if (source === "unassigned_holdings") {
    return "未分配持仓";
  }
  const [sourceType] = source.split(":", 1);
  const labels: Record<string, string> = {
    manual: "手工交易",
    rebalance_proposal: "再平衡建议",
    research_signal: "研究信号",
    strategy_signal: "策略信号",
    target_strategy_sleeve: "策略袖套",
  };
  return labels[sourceType] ?? source;
}
