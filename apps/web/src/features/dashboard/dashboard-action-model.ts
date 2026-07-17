import type { ActionListItem } from "@/components/layout/action-list";
import type { StatusTone } from "@/components/ui/status-pill";
import type { DataOverviewRead } from "@/types/datahub";
import type { ReviewOverviewRead } from "@/types/review";
import type { SettingsOverviewRead } from "@/types/settings";
import type { SignalRead } from "@/types/strategy";
import type { TradingOverviewRead } from "@/types/trading";

import { buildDataQualityActionItems } from "@/features/data/data-item-model";
import { buildReviewActionItems } from "@/features/review/review-action-model";
import { buildResearchSignalActionItems } from "@/features/research/research-action-model";
import { buildSettingsActionItems } from "@/features/settings/settings-action-model";
import { buildTradingOverviewActionItems } from "@/features/trading/trading-action-model";

export type DashboardSnapshot = {
  trading: TradingOverviewRead | null;
  data: DataOverviewRead | null;
  settings: SettingsOverviewRead | null;
  review: ReviewOverviewRead | null;
  signals: SignalRead[] | null;
  research?: DashboardResearchSnapshot | null;
  errors: string[];
};

export type DashboardResearchSnapshot = {
  marketCount: number;
  instrumentCount: number;
  watchlistItemCount: number;
  strategyCount: number;
  backtestCount: number;
};

type PriorityItem = ActionListItem & {
  href: string;
  weight: number;
};

type DashboardVerdict = {
  tone: StatusTone;
  label: string;
  description: string;
};

function dashboardReviewPriority(item: ActionListItem): PriorityItem {
  const weightByTitle: Record<string, number> = {
    本期尚未形成每日复盘: 60,
    本期交易归因尚未覆盖: 59,
    缺少绩效分析基准: 58,
    本期错误沉淀需要复查: 57,
    复盘改进动作尚未闭环: 55,
  };

  return {
    ...item,
    actionLabel: item.title === "复盘改进动作尚未闭环" ? "去闭环复盘动作" : item.actionLabel,
    href: item.href ?? "/reviews/journal",
    label: item.title === "复盘改进动作尚未闭环" ? "复盘" : item.label,
    weight: weightByTitle[item.title] ?? 55,
  };
}

function dashboardTradingPriority(item: ActionListItem): PriorityItem {
  const weightByTitle: Record<string, number> = {
    有交易计划等待预检查: 80,
    交易数据质量需要确认: 78,
    有预警计划需要说明: 75,
    有订单等待执行跟踪: 72,
  };

  return {
    ...item,
    href: item.href ?? "/trading/risk",
    weight: weightByTitle[item.title] ?? (item.tone === "failed" ? 88 : item.tone === "degraded" ? 74 : 70),
  };
}

function dashboardDataPriority(item: ActionListItem): PriorityItem {
  const weightByTitle: Record<string, number> = {
    数据质量存在待处理事项: 82,
    "先处理质量问题，再补跑关联同步数据。": 82,
  };

  return {
    ...item,
    href: item.href ?? "/data/items",
    weight: weightByTitle[item.title] ?? (item.tone === "failed" ? 88 : 82),
  };
}

function dashboardSettingsPriority(item: ActionListItem): PriorityItem {
  const weightByTitle: Record<string, number> = {
    交易安全门已启用: 100,
    实盘权限已开启: 90,
    尚未建立账本账户: 86,
    尚未配置交易连接: 85,
    系统运行事项需要确认: 65,
  };

  return {
    ...item,
    href: item.href ?? "/settings",
    weight: weightByTitle[item.title] ?? (item.tone === "failed" ? 88 : item.tone === "degraded" ? 65 : 60),
  };
}

function dashboardResearchPriority(item: ActionListItem): PriorityItem {
  const weightByTitle: Record<string, number> = {
    有策略信号等待研究确认: 70,
  };

  return {
    ...item,
    href: item.href ?? "/research/signal-desk",
    weight: weightByTitle[item.title] ?? (item.tone === "degraded" ? 70 : 60),
  };
}

export function buildDashboardPriorityItems(snapshot: DashboardSnapshot): ActionListItem[] {
  const items: PriorityItem[] = [];
  const { trading, data, settings, review } = snapshot;

  if (settings) {
    items.push(
      ...buildSettingsActionItems(settings)
        .filter(
          (item) =>
            item.title !== "尚未配置交易连接" || settings.summary.live_trading_enabled,
        )
        .map((item) => {
          if (item.title === "尚未建立账本账户") {
            return dashboardSettingsPriority({
              ...item,
              actionLabel: "去创建模拟账本",
              href: "/dashboard#investment-workflow",
            });
          }
          return dashboardSettingsPriority(item);
        }),
    );
  }

  if (!settings && trading?.summary.emergency_stop_active) {
    items.push({
      title: "交易安全门已阻断",
      description: "紧急停止处于启用状态，先处理交易保护，再继续任何执行动作。",
      href: "/settings/trading-access",
      tone: "failed",
      label: "必须先处理",
      actionLabel: "去处理交易保护",
      weight: 100,
    });
  }

  if (!settings && trading?.summary.live_trading_enabled) {
    items.push({
      title: "实盘权限已开启",
      description: "真实委托能力处于开启状态，先确认券商连接、账户边界和交易保护，再推进计划确认。",
      href: "/settings/trading-access",
      tone: "degraded",
      label: "实盘权限",
      actionLabel: "去核验实盘权限",
      weight: 90,
    });
  }

  if (!settings && trading?.summary.account_count === 0) {
    items.push({
      title: "尚未建立账本账户",
      description: "缺少可用于下单前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。",
      href: "/settings/trading-access",
      tone: "neutral",
      label: "账本账户",
      actionLabel: "去核对账户边界",
      weight: 86,
    });
  }

  if (trading) {
    items.push(
      ...buildTradingOverviewActionItems(trading.pending_actions ?? [], trading.summary).map(
        dashboardTradingPriority,
      ),
    );
  }

  if (snapshot.signals) {
    items.push(...buildResearchSignalActionItems(snapshot.signals).map(dashboardResearchPriority));
  }

  if (data) {
    items.push(...buildDataQualityActionItems(data).map(dashboardDataPriority));
  }

  if (review) {
    items.push(...buildReviewActionItems(review).map(dashboardReviewPriority));
  }

  return items
    .sort((left, right) => right.weight - left.weight)
    .slice(0, 5)
    .map((item) => ({
      title: item.title,
      description: item.description,
      href: item.href,
      tone: item.tone,
      label: item.label,
      actionLabel: item.actionLabel,
    }));
}

export function buildDashboardVerdict(snapshot: DashboardSnapshot): DashboardVerdict {
  const priorityItems = buildDashboardPriorityItems(snapshot);
  const hasFailed = priorityItems.some((item) => item.tone === "failed");
  const hasWarnings = priorityItems.length > 0 || snapshot.errors.length > 0;

  if (hasFailed) {
    return {
      tone: "failed",
      label: "先暂停交易动作",
      description: "存在高优先级安全约束，先处理阻断项，再进入计划确认或订单执行。",
    };
  }

  if (hasWarnings) {
    return {
      tone: "degraded",
      label: "先处理待办",
      description: "今天可以继续推进，但建议按优先级先处理数据、风控和复盘事项。",
    };
  }

  return {
    tone: "ok",
    label: "可以按流程推进",
    description: "暂无必须立即处理的阻断项，可按数据、风险、计划、复盘顺序推进。",
  };
}
