import type { ActionListItem } from "@/components/layout/action-list";
import type { ReviewOverviewRead } from "@/types/review";

export function buildReviewActionItems(overview: ReviewOverviewRead): ActionListItem[] {
  const items: ActionListItem[] = [];

  if (overview.open_action_item_count > 0) {
    items.push({
      title: "复盘改进动作尚未完成",
      description: `${overview.open_action_item_count} 个改进动作需要跟进，避免同类问题在下一次交易中重复出现。`,
      href: "/reviews/periodic",
      label: "待处理",
      actionLabel: "处理改进动作",
      tone: "degraded",
    });
  }

  if (overview.daily_review_count === 0) {
    items.push({
      title: "本期尚未形成每日复盘",
      description: "先补一条每日复盘，把市场判断、执行纪律和改进动作记录下来。",
      href: "/reviews/periodic",
      label: "每日复盘",
      actionLabel: "去补每日复盘",
      tone: "degraded",
    });
  }

  if (
    overview.mistake_count > 0 &&
    overview.open_action_item_count === 0 &&
    overview.daily_review_count > 0 &&
    overview.trade_count > 0 &&
    overview.trade_review_count > 0 &&
    Boolean(overview.latest_performance_date)
  ) {
    items.push({
      title: "本期错误沉淀需要复查",
      description: `${overview.mistake_count} 条错误记录已沉淀，建议回看错误类型和触发场景，确认下期交易前检查是否需要调整。`,
      href: "/reviews/decisions",
      label: "错误沉淀",
      actionLabel: "去复查错误",
      tone: "neutral",
    });
  }

  if (overview.trade_count > 0 && overview.trade_review_count === 0) {
    items.push({
      title: "本期交易复盘尚未覆盖",
      description: "把最近成交补充交易逻辑、执行偏差和归因结论，避免只看盈亏。",
      href: "/reviews/decisions",
      label: "交易复盘",
      actionLabel: "去补交易复盘",
      tone: "degraded",
    });
  }

  if (!overview.latest_performance_date) {
    items.push({
      title: "缺少绩效分析基准",
      description: "先生成或同步绩效数据，再判断本期收益是否来自计划内行为。",
      href: "/reviews/attribution",
      label: "绩效分析",
      actionLabel: "去生成绩效基准",
      tone: "neutral",
    });
  }

  return items;
}
