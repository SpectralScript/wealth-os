import { describe, expect, it } from "vitest";

import type { ReviewOverviewRead } from "@/types/review";

import { buildReviewActionItems } from "./review-action-model";

const overview = {
  portfolio_id: "portfolio-1",
  start: "2026-06-01",
  end: "2026-06-30",
  daily_review_count: 1,
  trade_count: 1,
  trade_review_count: 1,
  mistake_count: 1,
  open_action_item_count: 2,
  latest_performance_date: "2026-06-03",
  latest_return_rate: "0.01000000",
  total_return_rate: "0.02000000",
  total_realized_pnl: "1200.0000",
  total_unrealized_pnl: "800.0000",
  total_fee: "6.0000",
  net_pnl: "1994.0000",
} satisfies ReviewOverviewRead;

describe("review action model", () => {
  it("把复盘总览聚合指标映射为待办事项", () => {
    expect(buildReviewActionItems(overview)).toEqual([
      {
        title: "复盘改进动作尚未完成",
        description: "2 个改进动作需要跟进，避免同类问题在下一次交易中重复出现。",
        href: "/reviews/periodic",
        label: "待处理",
        actionLabel: "处理改进动作",
        tone: "degraded",
      },
    ]);
  });

  it("在缺少复盘覆盖时提示补齐每日、交易和绩效复盘", () => {
    expect(
      buildReviewActionItems({
        ...overview,
        daily_review_count: 0,
        trade_count: 1,
        trade_review_count: 0,
        open_action_item_count: 0,
        latest_performance_date: null,
      }),
    ).toEqual([
      {
        title: "本期尚未形成每日复盘",
        description: "先补一条每日复盘，把市场判断、执行纪律和改进动作记录下来。",
        href: "/reviews/periodic",
        label: "每日复盘",
        actionLabel: "去补每日复盘",
        tone: "degraded",
      },
      {
        title: "本期交易复盘尚未覆盖",
        description: "把最近成交补充交易逻辑、执行偏差和归因结论，避免只看盈亏。",
        href: "/reviews/decisions",
        label: "交易复盘",
        actionLabel: "去补交易复盘",
        tone: "degraded",
      },
      {
        title: "缺少绩效分析基准",
        description: "先生成或同步绩效数据，再判断本期收益是否来自计划内行为。",
        href: "/reviews/attribution",
        label: "绩效分析",
        actionLabel: "去生成绩效基准",
        tone: "neutral",
      },
    ]);
  });

  it("本期没有成交时不提示补交易复盘", () => {
    expect(
      buildReviewActionItems({
        ...overview,
        open_action_item_count: 0,
        trade_count: 0,
        trade_review_count: 0,
      }),
    ).toEqual([]);
  });

  it("有错误沉淀但改进动作已关闭时提示复查错误模式", () => {
    expect(
      buildReviewActionItems({
        ...overview,
        mistake_count: 3,
        open_action_item_count: 0,
      }),
    ).toEqual([
      {
        title: "本期错误沉淀需要复查",
        description: "3 条错误记录已沉淀，建议回看错误类型和触发场景，确认下期交易前检查是否需要调整。",
        href: "/reviews/decisions",
        label: "错误沉淀",
        actionLabel: "去复查错误",
        tone: "neutral",
      },
    ]);
  });
});
