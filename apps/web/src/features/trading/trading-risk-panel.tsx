import Link from "next/link";

import { Card, CardContent } from "@/components/ui/card";
import { EvidenceList } from "@/components/layout/evidence-list";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import type { TradingOverviewRead } from "@/types/trading";

import {
  brokerTypeText,
  checkTypeText,
  evidenceItems,
  formatDateTime,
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
};

export function TradingRiskPanel({ overview }: TradingRiskPanelProps) {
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
            label="紧急停止"
            value={overview.summary.emergency_stop_active ? "启用" : "关闭"}
          />
        </div>
      </TradingSection>

      <TradingSection
        description="保留每次交易前检查的证据，便于解释预警和阻断结果。"
        title="交易前检查记录"
      >
        <div className="flex flex-col gap-3">
          {overview.risk_checks.map((check) => (
            <Card className="bg-surface shadow-none" key={check.id}>
              <CardContent className="p-4">
                <div className="grid gap-4 lg:grid-cols-[0.9fr_1.1fr]">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusPill tone={riskTone(check.status)}>
                        {riskStatusText(check.status)}
                      </StatusPill>
                      <span className="text-sm font-semibold text-foreground">
                        {checkTypeText(check.check_type)}
                      </span>
                      <StatusPill tone={severityTone(check.severity)}>
                        {severityText(check.severity)}
                      </StatusPill>
                    </div>
                    <p className="mt-3 text-sm leading-6 text-muted-foreground">{check.message}</p>
                    <p className="mt-2 text-xs text-muted-foreground">
                      {formatDateTime(check.checked_at)}
                    </p>
                  </div>
                  <EvidenceList
                    className="bg-muted/20"
                    emptyActionItems={[
                      { href: "/trading/plans", label: "查看交易计划" },
                      { href: "/data/runs", label: "查看同步任务", variant: "outline" },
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
          {overview.risk_checks.length === 0 ? (
            <EmptyState title="暂无交易前检查"
              action={
                <EmptyActionGroup label="交易前检查恢复路径">
                  <Button asChild size="sm">
                    <Link href="/trading/plans">查看交易计划</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/settings/trading-access">配置交易接入</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              暂无交易前检查。先回到待审核交易计划运行预检查，确认通过、警告或阻断原因后再决定是否批准。
            </EmptyState>
          ) : null}
        </div>
      </TradingSection>

      <TradingSection
        description="交易依赖的数据异常会改变检查结论，需要和风控结果放在同一处处理。"
        title="数据质量影响"
      >
        <div className="flex flex-col gap-3">
          {overview.data_quality_issues.map((issue) => (
            <Card className="border-warning/30 bg-warning/5 shadow-none" key={issue.id}>
              <CardContent className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-foreground">
                      {issueTypeText(issue.issue_type)}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {issue.dataset} / {issue.symbol ?? issue.market ?? "-"}
                    </p>
                  </div>
                  <StatusPill tone={severityTone(issue.severity)}>
                    {severityText(issue.severity)}
                  </StatusPill>
                </div>
                <p className="mt-4 text-sm leading-6 text-foreground">{issue.description}</p>
                <p className="mt-2 text-xs text-muted-foreground">
                  {issueStatusText(issue.status)} · 发现时间 {formatDateTime(issue.created_at)}
                </p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button asChild size="sm">
                    <Link href={`/data/items?dataset=${encodeURIComponent(issue.dataset)}`}>
                      修复这个数据集
                    </Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/data/runs">查看同步任务</Link>
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
          {overview.data_quality_issues.length === 0 ? (
            <EmptyState title="暂无交易数据质量问题"
              action={
                <EmptyActionGroup label="交易数据质量恢复路径">
                  <Button asChild size="sm" variant="outline">
                    <Link href="/data/sources">检查数据源</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/data/runs">查看同步任务</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              暂无交易数据质量问题。继续核对行情、持仓和成交同步任务，避免用过期数据批准交易计划。
            </EmptyState>
          ) : null}
        </div>
      </TradingSection>

      <TradingSection
        description="安全开关是交易的硬约束，独立于执行连接状态展示。"
        title="安全开关状态"
      >
        <div className="flex flex-col gap-3">
          {overview.broker_status.safety_switches.map((safetySwitch) => (
            <Card className="bg-muted/20 shadow-none" key={safetySwitch.id}>
              <CardContent className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm font-semibold text-foreground">
                    {switchText(safetySwitch.switch_code)}
                  </p>
                  <StatusPill tone={safetySwitch.is_active ? "failed" : "ok"}>
                    {safetySwitch.is_active ? "启用" : "关闭"}
                  </StatusPill>
                </div>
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
                    <Link href="/settings/trading-access">配置交易接入</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/trading/execution">查看订单执行</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              暂无安全开关记录。实盘前仍需确认交易接入、紧急停止和风控检查结果，不能把空记录视为自动放行。
            </EmptyState>
          ) : null}
        </div>
      </TradingSection>
    </>
  );
}
