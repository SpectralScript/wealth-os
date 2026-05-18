import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import type { TradingOverviewRead } from "@/types/trading";

import { formatDateTime } from "./trading-format";
import { TradingMetric, TradingSection } from "./trading-workspace-frame";

type TradingOverviewPanelProps = {
  overview: TradingOverviewRead;
};

export function TradingOverviewPanel({ overview }: TradingOverviewPanelProps) {
  const selectedPortfolio = overview.portfolios.find(
    (portfolio) => portfolio.id === overview.context.portfolio_id,
  );
  const selectedAccount = overview.accounts.find(
    (account) => account.id === overview.context.account_id,
  );

  return (
    <>
      <TradingSection title="交易指标摘要">
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
          <TradingMetric
            label="总权益"
            value={overview.portfolio_summary?.total_equity ?? "-"}
            detail={selectedPortfolio?.name ?? "尚未选择组合"}
          />
          <TradingMetric
            label="可用现金"
            value={overview.portfolio_summary?.available_cash ?? "-"}
            detail={selectedAccount?.name ?? "尚未选择账户"}
          />
          <TradingMetric label="持仓数量" value={overview.summary.position_count} />
          <TradingMetric label="待检查计划" value={overview.summary.pending_risk_count} />
          <TradingMetric label="预警计划" value={overview.summary.warn_order_plan_count} />
          <TradingMetric label="执行订单" value={overview.summary.submitted_order_count} />
        </div>
      </TradingSection>

      <TradingSection
        description="把需要人工介入的安全约束、交易前检查、订单执行和数据质量问题集中成一条队列。"
        title="待处理事项"
      >
        <div className="grid gap-3 lg:grid-cols-2">
          {overview.pending_actions.map((action) => (
            <Card className="bg-surface shadow-none" key={action.title}>
              <CardContent className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm font-semibold text-foreground">{action.title}</p>
                  <StatusPill tone={action.severity === "critical" ? "failed" : "degraded"}>
                    {action.severity === "critical" ? "高优先级" : "待处理"}
                  </StatusPill>
                </div>
                <p className="mt-3 text-sm leading-6 text-muted-foreground">{action.description}</p>
              </CardContent>
            </Card>
          ))}
          {overview.pending_actions.length === 0 ? (
            <EmptyState>当前没有必须立即处理的交易事项。</EmptyState>
          ) : null}
        </div>
      </TradingSection>

      <TradingSection title="上下文与安全状态">
        <div className="grid gap-3 lg:grid-cols-3">
          <Card className="bg-muted/20 shadow-none">
            <CardContent className="p-4">
              <p className="text-sm font-semibold text-foreground">
                {selectedPortfolio?.name ?? "未选择组合"}
              </p>
              <p className="mt-2 text-sm text-muted-foreground">
                交易日 {overview.context.trade_date}
              </p>
            </CardContent>
          </Card>
          <Card className="bg-muted/20 shadow-none">
            <CardContent className="p-4">
              <p className="text-sm font-semibold text-foreground">
                {selectedAccount?.name ?? "未选择账户"}
              </p>
              <p className="mt-2 text-sm text-muted-foreground">
                最近更新 {formatDateTime(selectedAccount?.updated_at)}
              </p>
            </CardContent>
          </Card>
          <Card className="bg-muted/20 shadow-none">
            <CardContent className="p-4">
              <div className="flex flex-wrap gap-2">
                <StatusPill tone={overview.summary.live_trading_enabled ? "degraded" : "neutral"}>
                  {overview.summary.live_trading_enabled ? "实盘已开启" : "实盘未开启"}
                </StatusPill>
                <StatusPill tone={overview.summary.emergency_stop_active ? "failed" : "ok"}>
                  {overview.summary.emergency_stop_active ? "紧急停止已启用" : "紧急停止未启用"}
                </StatusPill>
              </div>
              <p className="mt-3 text-sm text-muted-foreground">
                {overview.broker_status.connections[0]?.display_name ?? "暂无执行连接"}
              </p>
            </CardContent>
          </Card>
        </div>
      </TradingSection>
    </>
  );
}
