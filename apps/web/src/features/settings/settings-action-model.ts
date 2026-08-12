import type { ActionListItem } from "@/components/layout/action-list";
import type { SettingsOverviewRead } from "@/types/settings";

export function buildSettingsActionItems(overview: SettingsOverviewRead): ActionListItem[] {
  const items: ActionListItem[] = [];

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
      description: "缺少可用于决策前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。",
      href: "/settings/trading-access",
      label: "账本账户",
      actionLabel: "去核对账户边界",
      tone: "neutral",
    });
  }

  return items;
}
