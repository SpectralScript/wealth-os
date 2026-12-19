"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PagedItems } from "@/components/ui/paged-items";
import { CardGrid } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";
import { useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { TextareaField } from "@/components/ui/input-field";
import { Card, CardContent } from "@/components/ui/card";
import { EvidenceList } from "@/components/layout/evidence-list";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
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
  ReconciliationIssueRead,
  ReconciliationIssueResolve,
} from "@/types/broker";
import type { TradingOverviewRead } from "@/types/trading";

import {
  activeBrokerSafetySwitch,
  brokerTypeText,
  checkTypeText,
  evidenceItems,
  formatDateTime,
  formatMoney,
  formatPercent,
  issueStatusText,
  issueTypeText,
  riskStatusText,
  riskTone,
  safetyEnvironmentText,
  safetyScopeText,
  severityText,
  severityTone,
  switchText,
} from "./trading-format";
import { TradingMetric, TradingSection } from "./trading-workspace-frame";

type TradingRiskPanelProps = {
  overview: TradingOverviewRead;
  isSubmittingAction: boolean;
  onGenerateRiskSnapshot: () => void;
  onResolveReconciliationIssue?: (
    issueId: string,
    payload: ReconciliationIssueResolve,
  ) => void;
};

type RiskFxHistory = {
  currency: string;
  baseCurrency: string;
  providerCode: string;
  conversionMethod: string;
  targetDateCount: number;
};

function forwardScenarioEngineText(engine: string) {
  if (engine === "student_t") {
    return "Student-t 厚尾";
  }
  if (engine === "moving_block_bootstrap") {
    return "事件簇 Bootstrap";
  }
  return engine;
}

function readRiskFxHistories(
  dataLineage: Record<string, unknown> | undefined,
): RiskFxHistory[] {
  const rawHistories = dataLineage?.fx_histories;
  if (!Array.isArray(rawHistories)) {
    return [];
  }
  return rawHistories.flatMap((rawHistory) => {
    if (!rawHistory || typeof rawHistory !== "object") {
      return [];
    }
    const history = rawHistory as Record<string, unknown>;
    if (
      typeof history.currency !== "string" ||
      typeof history.base_currency !== "string" ||
      typeof history.provider_code !== "string" ||
      typeof history.conversion_method !== "string" ||
      typeof history.target_date_count !== "number"
    ) {
      return [];
    }
    return [
      {
        currency: history.currency,
        baseCurrency: history.base_currency,
        providerCode: history.provider_code,
        conversionMethod: history.conversion_method,
        targetDateCount: history.target_date_count,
      },
    ];
  });
}

export function TradingRiskPanel({
  overview,
  isSubmittingAction,
  onGenerateRiskSnapshot,
  onResolveReconciliationIssue,
}: TradingRiskPanelProps) {
  const stockLabel = useStockLabel();
  const activeSafetySwitch = activeBrokerSafetySwitch(overview.broker_status);
  const reconciliationIssues = (overview.reconciliation_runs ?? []).flatMap(
    (run) => run.issues,
  );
  const [selectedIssue, setSelectedIssue] = useState<ReconciliationIssueRead | null>(
    null,
  );
  const [resolutionStatus, setResolutionStatus] = useState<
    ReconciliationIssueResolve["status"]
  >("resolved");
  const [resolutionNote, setResolutionNote] = useState("");
  const latestRiskSnapshot = overview.wealth_quant_risk_receipts?.[0];
  const portfolioCurrency =
    overview.portfolios.find(
      (portfolio) => portfolio.id === overview.context.portfolio_id,
    )?.base_currency ?? "";
  const holdingLabels = new Map(
    (latestRiskSnapshot?.holdings ?? []).map((holding) => [
      String(holding.instrument_id ?? ""),
      stockLabel(String(holding.symbol ?? holding.instrument_id ?? "-")),
    ]),
  );
  const topRiskContributions = [...(latestRiskSnapshot?.contributions ?? [])]
    .sort(
      (left, right) =>
        Math.abs(Number(right.variance_contribution)) -
        Math.abs(Number(left.variance_contribution)),
    )
    .slice(0, 5);
  const riskFxHistories = readRiskFxHistories(
    latestRiskSnapshot?.data_lineage,
  );
  const currentHistoricalTail =
    latestRiskSnapshot?.historical_tail_risk?.current;
  const currentForwardScenarios =
    latestRiskSnapshot?.forward_scenario_risk?.current;

  function closeResolutionDialog() {
    setSelectedIssue(null);
    setResolutionStatus("resolved");
    setResolutionNote("");
  }

  return (
    <>
      <TradingSection title="风控指标摘要">
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
          <TradingMetric label="通过" value={overview.risk_summary.PASS ?? 0} />
          <TradingMetric label="警告" value={overview.risk_summary.WARN ?? 0} />
          <TradingMetric label="阻断" value={overview.risk_summary.BLOCK ?? 0} />
          <TradingMetric label="待检查计划" value={overview.summary.pending_risk_count} />
          <TradingMetric label="数据问题" value={overview.summary.open_data_quality_issue_count} />
          <TradingMetric
            label="安全阻断"
            value={activeSafetySwitch ? "启用" : "关闭"}
          />
        </div>
      </TradingSection>

      <TradingSection
        description="按当日真实持仓、点时复权日线和正式 FX 历史，在组合本位币下估计波动、尾部损失与证券风险贡献；有数据警告的快照只供人工审阅。"
        title="组合协方差风险"
      >
        {latestRiskSnapshot ? (
          <ContentLayout>
            <Card variant="flat">
              <CardContent>
                <InlineGroup align="start" justify="between" spacing="default">
                  <div>
                    <InlineGroup>
                      <StatusPill
                        tone={
                          latestRiskSnapshot.status === "ready"
                            ? "ok"
                            : "degraded"
                        }
                      >
                        {latestRiskSnapshot.status === "ready"
                          ? "数据就绪"
                          : "仅供审阅"}
                      </StatusPill>
                      <StatusPill
                        tone={
                          latestRiskSnapshot.dataset_snapshot_id
                            ? "ok"
                            : "degraded"
                        }
                      >
                        {latestRiskSnapshot.dataset_snapshot_id
                          ? `治理快照 ${latestRiskSnapshot.dataset_snapshot_id.slice(0, 8)}`
                          : "缺少治理快照（仅供审阅）"}
                      </StatusPill>
                      <span className="text-sm font-semibold text-foreground">
                        {latestRiskSnapshot.as_of} 风险快照
                      </span>
                    </InlineGroup>
                    <p className="mt-2 text-xs leading-5 text-muted-foreground">
                      {latestRiskSnapshot.window_start} 至{" "}
                      {latestRiskSnapshot.window_end} ·{" "}
                      {latestRiskSnapshot.observation_count} 个共同收益观测 ·{" "}
                      {latestRiskSnapshot.model_version}
                    </p>
                  </div>
                  <Button
                    disabled={
                      isSubmittingAction ||
                      !overview.context.portfolio_id ||
                      overview.positions.length === 0
                    }
                    onClick={onGenerateRiskSnapshot}
                    size="sm"
                    type="button"
                    variant="outline"
                  >
                    更新当日快照
                  </Button>
                </InlineGroup>
                <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
                  <TradingMetric
                    label={`组合总权益${portfolioCurrency ? `（${portfolioCurrency}）` : ""}`}
                    value={formatMoney(latestRiskSnapshot.total_equity)}
                  />
                  <TradingMetric
                    label="年化波动率"
                    value={formatPercent(latestRiskSnapshot.annualized_volatility)}
                  />
                  <TradingMetric
                    label={`单日 VaR 95%${portfolioCurrency ? `（${portfolioCurrency}）` : ""}`}
                    value={formatMoney(latestRiskSnapshot.daily_var_95)}
                  />
                  <TradingMetric
                    label={`单日 ES 95%${portfolioCurrency ? `（${portfolioCurrency}）` : ""}`}
                    value={formatMoney(
                      latestRiskSnapshot.daily_expected_shortfall_95,
                    )}
                  />
                  <TradingMetric
                    label="风险资产 HHI"
                    value={formatPercent(latestRiskSnapshot.concentration_hhi)}
                  />
                </div>
              </CardContent>
            </Card>

            {latestRiskSnapshot.findings.map((finding) => (
              <Card
                className="border-warning/30 bg-warning/5 shadow-none"
                key={`${finding.code}-${finding.instrument_id ?? ""}`}
              >
                <CardContent>
                  <InlineGroup>
                    <StatusPill tone="degraded">数据警告</StatusPill>
                    <span className="text-sm font-semibold text-foreground">
                      {finding.instrument_id
                        ? holdingLabels.get(finding.instrument_id) ??
                          finding.instrument_id
                        : "共同价格窗口"}
                    </span>
                  </InlineGroup>
                  <p className="mt-2 text-sm leading-6 text-muted-foreground">
                    {finding.message}
                  </p>
                </CardContent>
              </Card>
            ))}

            <Tabs defaultValue={currentHistoricalTail ? "history" : currentForwardScenarios ? "forward" : "sources"}>
              <TabsList level={2} aria-label="组合风险分析">
                <TabsTrigger value="history">历史压力</TabsTrigger>
                <TabsTrigger value="forward">前瞻情景</TabsTrigger>
                <TabsTrigger value="sources">风险贡献与依据</TabsTrigger>
              </TabsList>
              <TabsContent value="history">
                {currentHistoricalTail ? (
                  <Card className="border-warning/25 bg-warning/5 shadow-none">
                    <CardContent>
                      <InlineGroup align="start" justify="between" spacing="default">
                        <div>
                          <InlineGroup>
                            <p className="text-sm font-semibold text-foreground">
                              当前权重历史尾部与压力窗口
                            </p>
                            <StatusPill tone="degraded">非参数历史模拟</StatusPill>
                          </InlineGroup>
                          <p className="mt-2 text-xs leading-5 text-muted-foreground">
                            {currentHistoricalTail.observation_count} 个本位币共同收益 ·
                            最差 {currentHistoricalTail.tail_observation_count} 个观测形成
                            95% 尾部 · {currentHistoricalTail.model_version}
                          </p>
                        </div>
                        <p className="text-xs leading-5 text-muted-foreground">
                          假设当前权重每日再平衡，现金收益按 0 计
                        </p>
                      </InlineGroup>
                      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                        <TradingMetric
                          label="历史 VaR 95%"
                          value={formatMoney(currentHistoricalTail.historical_var_95)}
                        />
                        <TradingMetric
                          label="历史 ES 95%"
                          value={formatMoney(
                            currentHistoricalTail.historical_expected_shortfall_95,
                          )}
                        />
                        <TradingMetric
                          label={`最差单日 · ${currentHistoricalTail.worst_date}`}
                          value={`${formatMoney(currentHistoricalTail.worst_daily_loss)} · ${formatPercent(currentHistoricalTail.worst_daily_return)}`}
                        />
                        <TradingMetric
                          label={`${currentHistoricalTail.drawdown_peak_date} 至 ${currentHistoricalTail.drawdown_trough_date}`}
                          value={`回撤 ${formatPercent(currentHistoricalTail.maximum_drawdown)} · ${formatMoney(currentHistoricalTail.maximum_drawdown_loss)}`}
                        />
                      </div>
                      <div className="mt-4 grid gap-3 lg:grid-cols-[1.2fr_0.8fr]">
                        <div className="rounded-md border border-border/70 bg-background/80 p-3">
                          <p className="text-xs font-medium text-foreground">
                            最差历史情景
                          </p>
                          <div className="mt-2 flex flex-col gap-2">
                            {currentHistoricalTail.scenarios.slice(0, 3).map((scenario) => {
                              const contributor = scenario.asset_contributions[0];
                              return (
                                <div
                                  className="flex flex-wrap items-center justify-between gap-2 text-xs"
                                  key={scenario.trade_date}
                                >
                                  <span className="text-muted-foreground">
                                    {scenario.trade_date} · 组合{" "}
                                    {formatPercent(scenario.portfolio_return)}
                                    {contributor
                                      ? ` · 主要拖累 ${
                                          holdingLabels.get(contributor.instrument_id) ??
                                          contributor.instrument_id
                                        }`
                                      : ""}
                                  </span>
                                  <span className="font-medium tabular-nums text-foreground">
                                    {formatMoney(scenario.loss_amount)}
                                  </span>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                        <div className="rounded-md border border-border/70 bg-background/80 p-3">
                          <p className="text-xs font-medium text-foreground">
                            分布诊断
                          </p>
                          <p className="mt-2 text-xs leading-5 text-muted-foreground">
                            偏度{" "}
                            {currentHistoricalTail.skewness == null
                              ? "—"
                              : currentHistoricalTail.skewness.toFixed(2)}
                            {" · "}
                            超额峰度{" "}
                            {currentHistoricalTail.excess_kurtosis == null
                              ? "—"
                              : currentHistoricalTail.excess_kurtosis.toFixed(2)}
                            。负偏或高峰度说明正态 VaR 可能低估尾部，应同时查看历史
                            VaR、ES 与最差情景。
                          </p>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                ) : (
                  <Card variant="inset" className="border-border/70">
                    <CardContent className="p-4 text-sm leading-6 text-muted-foreground">
                      该历史快照尚未保存非参数尾部证据。更新当日快照后可查看历史
                      VaR、ES、最差日和当前权重历史回撤。
                    </CardContent>
                  </Card>
                )}
              </TabsContent>
              <TabsContent value="forward">
                {currentForwardScenarios ? (
                  <Card className="border-primary/20 bg-primary/5 shadow-none">
                    <CardContent>
                      <InlineGroup align="start" justify="between" spacing="default">
                        <div>
                          <InlineGroup>
                            <p className="text-sm font-semibold text-foreground">
                              {currentForwardScenarios.horizon_days} 交易日前瞻情景风险
                            </p>
                            <StatusPill tone="neutral">双引擎保守包络</StatusPill>
                          </InlineGroup>
                          <p className="mt-2 text-xs leading-5 text-muted-foreground">
                            共 {currentForwardScenarios.total_path_count.toLocaleString("zh-CN")}{" "}
                            条可复现路径 · Student-t 自由度{" "}
                            {currentForwardScenarios.student_t_degrees_of_freedom} ·{" "}
                            事件簇长度 {currentForwardScenarios.block_length} 日
                          </p>
                        </div>
                        <p className="text-xs leading-5 text-muted-foreground">
                          零漂移 · 固定权重每日再平衡 · seed{" "}
                          {currentForwardScenarios.seed}
                        </p>
                      </InlineGroup>
                      <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
                        <TradingMetric
                          label="保守 ES 95%"
                          value={formatMoney(
                            currentForwardScenarios.conservative
                              .expected_shortfall_95,
                          )}
                        />
                        <TradingMetric
                          label="保守 ES 99%"
                          value={formatMoney(
                            currentForwardScenarios.conservative
                              .expected_shortfall_99,
                          )}
                        />
                        <TradingMetric
                          label="期限亏损概率"
                          value={formatPercent(
                            currentForwardScenarios.conservative
                              .probability_of_loss,
                          )}
                        />
                        <TradingMetric
                          label="亏损超过 5%"
                          value={formatPercent(
                            currentForwardScenarios.conservative
                              .probability_of_loss_over_5_percent,
                          )}
                        />
                        <TradingMetric
                          label="亏损超过 10%"
                          value={formatPercent(
                            currentForwardScenarios.conservative
                              .probability_of_loss_over_10_percent,
                          )}
                        />
                        <TradingMetric
                          label="最大回撤 P95"
                          value={formatPercent(
                            currentForwardScenarios.conservative
                              .maximum_drawdown_95,
                          )}
                        />
                      </div>
                      <div className="mt-4 overflow-hidden rounded-md border border-border/70 bg-background/80">
                        <Table>
                          <TableHeader>
                            <TableRow>
                              <TableHead>引擎</TableHead>
                              <TableHead className="text-right">ES 95%</TableHead>
                              <TableHead className="text-right">ES 99%</TableHead>
                              <TableHead className="text-right">亏损概率</TableHead>
                              <TableHead className="text-right">回撤 P95</TableHead>
                            </TableRow>
                          </TableHeader>
                          <TableBody>
                            {currentForwardScenarios.engines.map((engine) => (
                              <TableRow key={engine.engine}>
                                <TableCell>
                                  <div className="font-medium text-foreground">
                                    {forwardScenarioEngineText(engine.engine)}
                                  </div>
                                  <div className="mt-1 text-xs text-muted-foreground">
                                    {engine.path_count.toLocaleString("zh-CN")} 条路径
                                  </div>
                                </TableCell>
                                <TableCell className="text-right tabular-nums">
                                  {formatMoney(engine.expected_shortfall_95)}
                                </TableCell>
                                <TableCell className="text-right tabular-nums">
                                  {formatMoney(engine.expected_shortfall_99)}
                                </TableCell>
                                <TableCell className="text-right tabular-nums">
                                  {formatPercent(engine.probability_of_loss)}
                                </TableCell>
                                <TableCell className="text-right tabular-nums">
                                  {formatPercent(engine.maximum_drawdown_95)}
                                </TableCell>
                              </TableRow>
                            ))}
                          </TableBody>
                        </Table>
                      </div>
                      <p className="mt-3 text-xs leading-5 text-muted-foreground">
                        保守包络逐项取两个引擎中更高的风险值：Student-t
                        用厚尾分布覆盖未出现过的冲击，事件簇 Bootstrap
                        保留历史连续波动。概率是模型情景占比，不是收益预测或损失保证；
                        该结果不提供单证券路径归因。
                      </p>
                    </CardContent>
                  </Card>
                ) : (
                  <Card variant="inset" className="border-border/70">
                    <CardContent className="p-4 text-sm leading-6 text-muted-foreground">
                      该历史快照尚未保存前瞻路径证据。更新当日快照后可查看
                      Student-t 厚尾、事件簇 Bootstrap 和两者的保守风险包络。
                    </CardContent>
                  </Card>
                )}
              </TabsContent>
              <TabsContent value="sources">
                <CardGrid embedded aria-label="风险核对" layout="pair">
                  <Card variant="inset">
                    <CardContent>
                      <p className="text-sm font-semibold text-foreground">
                        主要方差贡献
                      </p>
                      <div className="mt-3 flex flex-col gap-3">
                        {topRiskContributions.map((contribution) => (
                          <div
                            className="flex items-center justify-between gap-3 text-sm"
                            key={contribution.instrument_id}
                          >
                            <div>
                              <p className="font-medium text-foreground">
                                {holdingLabels.get(contribution.instrument_id) ??
                                  contribution.instrument_id}
                              </p>
                              <p className="mt-1 text-xs text-muted-foreground">
                                持仓权重 {formatPercent(contribution.weight)} · 单资产波动{" "}
                                {formatPercent(contribution.annualized_volatility)}
                              </p>
                            </div>
                            <span className="font-semibold tabular-nums text-foreground">
                              {formatPercent(contribution.variance_contribution)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </CardContent>
                  </Card>
                  <Card variant="inset">
                    <CardContent>
                      <p className="text-sm font-semibold text-foreground">
                        模型使用边界
                      </p>
                      <p className="mt-3 text-sm leading-6 text-muted-foreground">
                        协方差 VaR 与 ES 使用正态分布近似；历史模拟保留实际偏度和厚尾，
                        两者共同用于日常风险变化监测。它们都不是未来极端损失保证，
                        流动性、政策压力和订单前检查仍独立生效。
                      </p>
                      {riskFxHistories.length > 0 ? (
                        <div className="mt-3 border-t border-border/70 pt-3">
                          <p className="text-xs font-medium text-foreground">
                            本位币收益矩阵
                          </p>
                          <div className="mt-2 flex flex-col gap-1">
                            {riskFxHistories.map((history) => (
                              <p
                                className="text-xs leading-5 text-muted-foreground"
                                key={`${history.currency}-${history.baseCurrency}`}
                              >
                                {history.currency}/{history.baseCurrency} ·{" "}
                                {history.providerCode} ·{" "}
                                {history.conversionMethod === "inverse"
                                  ? "倒数换算"
                                  : "直接换算"}{" "}
                                · {history.targetDateCount} 个估值日
                              </p>
                            ))}
                          </div>
                        </div>
                      ) : null}
                      <p className="mt-2 text-xs leading-5 text-muted-foreground">
                        输入哈希 {latestRiskSnapshot.input_hash.slice(0, 12)}… ·
                        生成时间 {formatDateTime(latestRiskSnapshot.created_at)}
                      </p>
                    </CardContent>
                  </Card>
                </CardGrid>
              </TabsContent>
            </Tabs>
          </ContentLayout>
        ) : (
          <EmptyState
            action={
              <Button
                disabled={
                  isSubmittingAction ||
                  !overview.context.portfolio_id ||
                  overview.positions.length === 0
                }
                onClick={onGenerateRiskSnapshot}
                size="sm"
                type="button"
              >
                生成当日风险快照
              </Button>
            }
            title="尚无组合风险快照"
          >
            先确认当前持仓已绑定永久证券标识、日线与复权因子已同步；跨币种组合还需让正式 FX 历史覆盖完整回看窗口，再生成可复现的组合风险视图。
          </EmptyState>
        )}
      </TradingSection>

      <TradingSection
        description="安全开关是交易的硬约束，独立于执行连接状态展示。"
        title="安全开关状态"
      >
        <ContentLayout spacing="compact">
          {overview.broker_status.safety_switches.map((safetySwitch) => (
            <Card variant="inset" key={safetySwitch.id}>
              <CardContent>
                <InlineGroup justify="between" spacing="default">
                  <p className="text-sm font-semibold text-foreground">
                    {switchText(safetySwitch.switch_code)}
                  </p>
                  <StatusPill tone={safetySwitch.is_active ? "failed" : "ok"}>
                    {safetySwitch.is_active ? "启用" : "关闭"}
                  </StatusPill>
                </InlineGroup>
                <p className="mt-2 text-sm text-muted-foreground">
                  {safetySwitch.reason ?? "未填写原因。"}
                </p>
                <p className="mt-2 text-xs text-muted-foreground">
                  {safetyScopeText(safetySwitch.scope_type)} ·{" "}
                  {brokerTypeText(safetySwitch.broker_type)} /{" "}
                  {safetyEnvironmentText(safetySwitch.environment)}
                </p>
              </CardContent>
            </Card>
          ))}
          {overview.broker_status.safety_switches.length === 0 ? (
            <EmptyState title="暂无安全开关"
              action={
                <EmptyActionGroup label="安全开关恢复路径">
                  <Button asChild size="sm" variant="outline">
                    <Link href="/portfolio/accounts">配置组合账户</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/decisions/external-facts">查看外部事实</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              暂无安全开关记录。实盘前仍需确认交易接入、紧急停止和风控检查结果，不能把空记录视为自动放行。
            </EmptyState>
          ) : null}
        </ContentLayout>
      </TradingSection>

      <Tabs defaultValue={reconciliationIssues.length ? "broker" : overview.data_quality_issues.length ? "quality" : "checks"}>
        <TabsList level={2} aria-label="账户核对记录">
          <TabsTrigger value="broker">对账差异 · {reconciliationIssues.length}</TabsTrigger>
          <TabsTrigger value="quality">数据质量 · {overview.data_quality_issues.length}</TabsTrigger>
          <TabsTrigger value="checks">交易前检查 · {overview.risk_checks.length}</TabsTrigger>
        </TabsList>
        <TabsContent value="broker">
          <TradingSection
            description="人工处置只记录调查结论；安全开关必须等下一次完整账户快照通过后才会解除。"
            title="券商对账差异"
          >
            <ContentLayout spacing="compact">
              <PagedItems items={reconciliationIssues} size={4} label="券商对账差异">
                {(visible) => visible.map((issue) => (
                  <Card variant="inset" key={issue.id}>
                    <CardContent>
                      <InlineGroup align="start" justify="between" spacing="default">
                        <div>
                          <InlineGroup>
                            <StatusPill
                              tone={
                                issue.status === "open"
                                  ? "failed"
                                  : issue.status === "resolved"
                                    ? "ok"
                                    : "neutral"
                              }
                            >
                              {issueStatusText(issue.status)}
                            </StatusPill>
                            <span className="text-sm font-semibold text-foreground">
                              {issueTypeText(issue.issue_type)}
                            </span>
                            <StatusPill tone={severityTone(issue.severity)}>
                              {severityText(issue.severity)}
                            </StatusPill>
                          </InlineGroup>
                          <p className="mt-3 text-sm leading-6 text-foreground">
                            {issue.message}
                          </p>
                          <p className="mt-2 text-xs text-muted-foreground">
                            发现时间 {formatDateTime(issue.created_at)}
                          </p>
                          {issue.resolution_note ? (
                            <p className="mt-2 text-sm text-muted-foreground">
                              处置说明：{issue.resolution_note}
                            </p>
                          ) : null}
                        </div>
                        {issue.status === "open" && onResolveReconciliationIssue ? (
                          <Button
                            disabled={isSubmittingAction}
                            onClick={() => setSelectedIssue(issue)}
                            size="sm"
                            type="button"
                            variant="outline"
                          >
                            记录处置
                          </Button>
                        ) : null}
                      </InlineGroup>
                      <div className="mt-4 grid gap-3 lg:grid-cols-2">
                        <EvidenceList
                          emptyDescription="无内部预期证据"
                          emptyTitle="内部预期"
                          items={evidenceItems(issue.expected)}
                          title="内部预期"
                        />
                        <EvidenceList
                          emptyDescription="无券商实际证据"
                          emptyTitle="券商实际"
                          items={evidenceItems(issue.actual)}
                          title="券商实际"
                        />
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </PagedItems>
              {reconciliationIssues.length === 0 ? (
                <EmptyState
                  action={
                    <EmptyActionGroup label="券商对账巡检路径">
                      <Button asChild size="sm" variant="outline">
                        <Link href="/decisions/external-facts">查看外部事实</Link>
                      </Button>
                      <Button asChild size="sm" variant="outline">
                        <Link href="/portfolio/accounts">管理组合账户</Link>
                      </Button>
                    </EmptyActionGroup>
                  }
                  title="最近没有券商对账差异"
                >
                  继续核对账户快照时点和最近对账结果；没有差异记录不等于券商连接始终可用。
                </EmptyState>
              ) : null}
            </ContentLayout>
          </TradingSection>
        </TabsContent>
        <TabsContent value="quality">
          <TradingSection
            description="交易依赖的数据异常会改变检查结论，需要和风控结果放在同一处处理。"
            title="数据质量影响"
          >
            <ContentLayout spacing="compact">
              <PagedItems items={overview.data_quality_issues} size={4} label="数据质量影响">
                {(visible) => visible.map((issue) => (
                  <Card className="border-warning/30 bg-warning/5 shadow-none" key={issue.id}>
                    <CardContent>
                      <InlineGroup justify="between" spacing="default">
                        <div>
                          <p className="text-sm font-semibold text-foreground">
                            {issue.title}
                          </p>
                          <p className="mt-1 text-xs text-muted-foreground">
                            Asset {issue.data_asset_id} / Contract {issue.data_contract_id}
                          </p>
                        </div>
                        <StatusPill tone={issue.status === "open" ? "degraded" : "neutral"}>
                          {issueStatusText(issue.status)}
                        </StatusPill>
                      </InlineGroup>
                      <p className="mt-4 text-sm leading-6 text-foreground">{issue.description}</p>
                      <p className="mt-2 text-xs text-muted-foreground">
                        {issueStatusText(issue.status)} · 发现时间 {formatDateTime(issue.created_at)}
                      </p>
                      <div className="mt-4 flex flex-wrap gap-2">
                        <Button asChild size="sm">
                          <Link href="/data/assets">查看相关标准数据</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href="/data/sources">查看同步任务</Link>
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </PagedItems>
              {overview.data_quality_issues.length === 0 ? (
                <EmptyState title="暂无交易数据质量问题"
                  action={
                    <EmptyActionGroup label="交易数据质量恢复路径">
                      <Button asChild size="sm" variant="outline">
                        <Link href="/data/sources">检查数据源</Link>
                      </Button>
                      <Button asChild size="sm" variant="outline">
                        <Link href="/data/sources">查看同步任务</Link>
                      </Button>
                    </EmptyActionGroup>
                  }
                >
                  暂无决策数据质量问题。继续核对行情、持仓和成交同步任务，避免用过期数据批准调整建议。
                </EmptyState>
              ) : null}
            </ContentLayout>
          </TradingSection>
        </TabsContent>
        <TabsContent value="checks">
          <TradingSection
            description="保留每次交易前检查的证据，便于解释预警和阻断结果。"
            title="交易前检查记录"
          >
            <ContentLayout spacing="compact">
              <PagedItems items={overview.risk_checks} size={4} label="交易前检查记录">
                {(visible) => visible.map((check) => (
                  <Card variant="flat" key={check.id}>
                    <CardContent>
                      <div className="grid gap-4 lg:grid-cols-[0.9fr_1.1fr]">
                        <div>
                          <InlineGroup>
                            <StatusPill tone={riskTone(check.status)}>
                              {riskStatusText(check.status)}
                            </StatusPill>
                            <span className="text-sm font-semibold text-foreground">
                              {checkTypeText(check.check_type)}
                            </span>
                            <StatusPill tone={severityTone(check.severity)}>
                              {severityText(check.severity)}
                            </StatusPill>
                          </InlineGroup>
                          <p className="mt-3 text-sm leading-6 text-muted-foreground">{check.message}</p>
                          <p className="mt-2 text-xs text-muted-foreground">
                            {formatDateTime(check.checked_at)}
                          </p>
                        </div>
                        <EvidenceList
                          className="bg-muted/20"
                          emptyActionItems={[
                            { href: "/decisions/proposals", label: "查看投资决策" },
                            { href: "/data/sources", label: "查看同步任务", variant: "outline" },
                          ]}
                          emptyActionsLabel="风控证据恢复路径"
                          emptyDescription="暂无检查证据"
                          emptyTitle="暂无风控证据"
                          items={evidenceItems(check.evidence)}
                        />
                      </div>
                    </CardContent>
                  </Card>
                ))}
              </PagedItems>
              {overview.risk_checks.length === 0 ? (
                <EmptyState title="暂无交易前检查"
                  action={
                    <EmptyActionGroup label="交易前检查恢复路径">
                      <Button asChild size="sm">
                        <Link href="/decisions/proposals">查看投资决策</Link>
                      </Button>
                      <Button asChild size="sm" variant="outline">
                        <Link href="/portfolio/accounts">配置组合账户</Link>
                      </Button>
                    </EmptyActionGroup>
                  }
                >
                  暂无建议预检查。先回到待审核调整建议运行预检查，确认通过、警告或阻断原因后再决定是否批准。
                </EmptyState>
              ) : null}
            </ContentLayout>
          </TradingSection>
        </TabsContent>
      </Tabs>

      {onResolveReconciliationIssue ? <Dialog
        open={selectedIssue !== null}
        onOpenChange={(open) => {
          if (!open) {
            closeResolutionDialog();
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>记录券商对账差异处置</DialogTitle>
            <DialogDescription>
              保存调查结论不会解除交易阻断。修复事件或账本后，必须重新接收完整账户快照并通过对账。
            </DialogDescription>
          </DialogHeader>
          <FieldGroup>
            <Field>
              <FieldLabel htmlFor="reconciliation-resolution-status">
                处置结果
              </FieldLabel>
              <Select
                onValueChange={(value) =>
                  setResolutionStatus(value as ReconciliationIssueResolve["status"])
                }
                value={resolutionStatus}
              >
                <SelectTrigger
                  aria-label="处置结果"
                  id="reconciliation-resolution-status"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    <SelectItem value="resolved">已修复，等待复核</SelectItem>
                    <SelectItem value="ignored">确认误报并忽略</SelectItem>
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <TextareaField label="调查与处置说明"
              id="reconciliation-resolution-note"
              onChange={(event) => setResolutionNote(event.target.value)}
              placeholder="说明核对了哪些券商流水、补录了什么事件或为何确认是误报"
              value={resolutionNote}
            />
          </FieldGroup>
          <DialogFooter>
            <Button onClick={closeResolutionDialog} type="button" variant="outline">
              取消
            </Button>
            <Button
              disabled={
                isSubmittingAction ||
                !selectedIssue ||
                resolutionNote.trim().length < 10
              }
              onClick={() => {
                if (!selectedIssue || resolutionNote.trim().length < 10) {
                  return;
                }
                onResolveReconciliationIssue(selectedIssue.id, {
                  status: resolutionStatus,
                  resolution_note: resolutionNote.trim(),
                });
                closeResolutionDialog();
              }}
              type="button"
            >
              保存处置说明
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog> : null}
    </>
  );
}
