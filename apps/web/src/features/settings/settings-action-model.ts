import type { ActionListItem } from "@/components/layout/action-list";
import type { SettingsOverviewRead } from "@/types/settings";

export function buildSettingsActionItems(overview: SettingsOverviewRead): ActionListItem[] {
  const items: ActionListItem[] = [];

  if (overview.summary.emergency_stop_active) {
    items.push({
      title: "交易安全门已启用",
      description: "紧急停止正在阻断下单路径，先确认触发原因、影响范围和恢复条件。",
      href: "/settings/trading-access",
      label: "安全门",
      actionLabel: "去处理安全门",
      tone: "failed",
    });
  }

  if (overview.summary.live_trading_enabled) {
    items.push({
      title: "实盘权限已开启",
      description: "确认券商连接、交易保护和账户边界，避免在未核验状态下提交真实委托。",
      href: "/settings/trading-access",
      label: "实盘权限",
      actionLabel: "去核验实盘权限",
      tone: "degraded",
    });
  }

  if (overview.summary.system_issue_count > 0) {
    items.push({
      title: "系统运行事项需要确认",
      description: `${overview.summary.system_issue_count} 个运行组件存在待处理状态，先检查数据保存、备份保护、服务可用性和策略健康告警。`,
      href: "/settings/system",
      label: "系统运行",
      actionLabel: "去检查系统运行",
      tone: "degraded",
    });
  }

  if (overview.summary.active_account_count === 0) {
    items.push({
      title: "尚未建立账本账户",
      description: "缺少可用于下单前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。",
      href: "/settings/trading-access",
      label: "账本账户",
      actionLabel: "去核对账户边界",
      tone: "neutral",
    });
  }

  if (overview.summary.broker_connection_count === 0) {
    items.push({
      title: "尚未配置交易连接",
      description: "先建立模拟或实盘券商连接，再把研究信号、风控检查和交易执行串起来。",
      href: "/settings/trading-access",
      label: "交易接入",
      actionLabel: "去配置交易连接",
      tone: "neutral",
    });
  }

  return items;
}
