import { ActionList } from "@/components/layout/action-list";
import type { TradingOverviewRead } from "@/types/trading";

import { buildTradingOverviewActionItems } from "./trading-action-model";
import { activeBrokerSafetySwitch, formatDateTime } from "./trading-format";
import {
  TradingInfoTile,
  TradingMetric,
  TradingSection,
  TradingStatusTile,
} from "./trading-workspace-frame";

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
  const activeSafetySwitch = activeBrokerSafetySwitch(overview.broker_status);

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
        <ActionList
          className="lg:grid lg:grid-cols-2"
          emptyActionItems={[
            { href: "/trading/risk", label: "检查交易前风控" },
            { href: "/trading/plans", label: "查看交易计划", variant: "outline" },
          ]}
          emptyActionsLabel="交易待办巡检路径"
          emptyDescription="当前没有必须立即处理的交易事项。"
          emptyTitle="暂无交易待办"
          items={buildTradingOverviewActionItems(overview.pending_actions, overview.summary)}
        />
      </TradingSection>

      <TradingSection title="上下文与安全状态">
        <div className="grid gap-3 lg:grid-cols-3">
          <TradingInfoTile
            detail={`交易日 ${overview.context.trade_date}`}
            label="当前组合"
            value={selectedPortfolio?.name ?? "未选择组合"}
          />
          <TradingInfoTile
            detail={`最近更新 ${formatDateTime(selectedAccount?.updated_at)}`}
            label="当前账户"
            value={selectedAccount?.name ?? "未选择账户"}
          />
          <TradingStatusTile
            detail={overview.broker_status.connections[0]?.display_name ?? "暂无执行连接"}
            label={overview.summary.live_trading_enabled ? "实盘交易" : "模拟交易"}
            status={
              activeSafetySwitch
                ? activeSafetySwitch.switch_code === "emergency_stop"
                  ? "紧急停止已启用"
                  : "交易安全门已阻断"
                : overview.summary.live_trading_enabled
                  ? "实盘已开启"
                  : "交易保护正常"
            }
            tone={
              activeSafetySwitch
                ? "failed"
                : overview.summary.live_trading_enabled
                  ? "degraded"
                  : "ok"
            }
          />
        </div>
      </TradingSection>
    </>
  );
}
