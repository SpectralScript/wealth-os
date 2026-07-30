import { describe, expect, it } from "vitest";

import type { TradingOverviewSummaryRead, TradingPendingActionRead } from "@/types/trading";

import { buildTradingActionItems, buildTradingOverviewActionItems } from "./trading-action-model";

const summary = {
  account_count: 1,
  block_order_plan_count: 0,
  emergency_stop_active: false,
  filled_order_count: 0,
  live_trading_enabled: false,
  open_data_quality_issue_count: 0,
  open_order_plan_count: 0,
  pass_order_plan_count: 0,
  pending_risk_count: 0,
  portfolio_count: 1,
  position_count: 1,
  risk_check_count: 0,
  submitted_order_count: 0,
  trade_count: 0,
  warn_order_plan_count: 0,
} satisfies TradingOverviewSummaryRead;

const actions = [
  {
    action_type: "emergency_stop",
    severity: "critical",
    title: "紧急停止已启用",
    description: "当前安全开关处于启用状态。",
    subject_type: "broker_safety",
    subject_id: null,
  },
  {
    action_type: "risk_check_required",
    severity: "warning",
    title: "000001.SZ 需要执行交易前检查",
    description: "交易计划尚未完成预检查。",
    subject_type: "order_plan",
    subject_id: "plan-1",
  },
  {
    action_type: "order_submitted",
    severity: "info",
    title: "订单等待成交确认",
    description: "已提交订单需要跟踪执行状态。",
    subject_type: "order",
    subject_id: "order-1",
  },
  {
    action_type: "trade_review_required",
    severity: "info",
    title: "成交需要补充复盘",
    description: "成交后需要补齐交易复盘。",
    subject_type: "trade",
    subject_id: "trade-1",
  },
  {
    action_type: "data_quality",
    severity: "warning",
    title: "数据质量待处理",
    description: "行情数据滞后。",
    subject_type: "data_quality_issue",
    subject_id: "issue-1",
  },
] satisfies TradingPendingActionRead[];

describe("trading action model", () => {
  it("把交易待办映射为用户可处理的工作区入口", () => {
    expect(buildTradingActionItems(actions)).toEqual([
      {
        title: "紧急停止已启用",
        description: "当前安全开关处于启用状态。",
        label: "高优先级",
        actionLabel: "去检查风控",
        tone: "failed",
        href: "/trading/risk",
      },
      {
        title: "000001.SZ 需要执行交易前检查",
        description: "交易计划尚未完成预检查。",
        label: "待处理",
        actionLabel: "去检查交易计划",
        tone: "degraded",
        href: "/trading/plans#order-plan-plan-1",
      },
      {
        title: "订单等待成交确认",
        description: "已提交订单需要跟踪执行状态。",
        label: "跟踪",
        actionLabel: "去跟踪订单执行",
        tone: "neutral",
        href: "/trading/execution#order-order-1",
      },
      {
        title: "成交需要补充复盘",
        description: "成交后需要补齐交易复盘。",
        label: "跟踪",
        actionLabel: "去补充交易复盘",
        tone: "neutral",
        href: "/reviews/trades?trade_id=trade-1",
      },
      {
        title: "数据质量待处理",
        description: "行情数据滞后。",
        label: "待处理",
        actionLabel: "去处理数据质量",
        tone: "degraded",
        href: "/data/quality",
      },
    ]);
  });

  it("未知主题默认进入风险页，避免待办没有处理入口", () => {
    expect(
      buildTradingActionItems([
        {
          action_type: "unknown",
          severity: "info",
          title: "未知交易事项",
          description: "需要人工判断。",
          subject_type: "unknown",
          subject_id: null,
        },
      ]),
    ).toEqual([
      {
        title: "未知交易事项",
        description: "需要人工判断。",
        label: "跟踪",
        actionLabel: "去检查风控",
        tone: "neutral",
        href: "/trading/risk",
      },
    ]);
  });

  it("策略信号类待办进入研究信号台，避免交易总览把研究确认误导到风控页", () => {
    expect(
      buildTradingActionItems([
        {
          action_type: "signal_confirmation_required",
          severity: "warning",
          title: "600000.SS 信号需要确认",
          description: "先核验信号来源、数据口径和交易前约束。",
          subject_type: "strategy_signal",
          subject_id: "signal-1",
        },
      ]),
    ).toEqual([
      {
        title: "600000.SS 信号需要确认",
        description: "先核验信号来源、数据口径和交易前约束。",
        label: "待处理",
        actionLabel: "去确认研究信号",
        tone: "degraded",
        href: "/research/signal-desk?signal_id=signal-1",
      },
    ]);
  });

  it("后端数据质量主题进入数据项工作台，避免质量问题误导到风控页", () => {
    expect(
      buildTradingActionItems([
        {
          action_type: "data_quality_issue",
          severity: "warning",
          title: "存在未关闭的数据质量问题",
          description: "1 个数据质量问题可能影响交易判断。",
          subject_type: "data_quality",
          subject_id: null,
        },
      ]),
    ).toEqual([
      {
        title: "存在未关闭的数据质量问题",
        description: "1 个数据质量问题可能影响交易判断。",
        label: "待处理",
        actionLabel: "去处理数据质量",
        tone: "degraded",
        href: "/data/quality",
      },
    ]);
  });

  it("公司行动核对待办进入持仓工作区", () => {
    expect(
      buildTradingActionItems([
        {
          action_type: "corporate_action_reconciliation_required",
          severity: "critical",
          title: "公司行动权益需要人工核对",
          description: "1 笔权益存在公告修订或实际到账差异。",
          subject_type: "corporate_action",
          subject_id: "entitlement-1",
        },
      ]),
    ).toEqual([
      {
        title: "公司行动权益需要人工核对",
        description: "1 笔权益存在公告修订或实际到账差异。",
        label: "高优先级",
        actionLabel: "去核对公司行动",
        tone: "failed",
        href: "/trading/positions",
      },
    ]);
  });

  it("待办队列为空但摘要仍有交易事项时生成兜底入口", () => {
    expect(
      buildTradingOverviewActionItems([], {
        ...summary,
        open_data_quality_issue_count: 1,
        pending_risk_count: 2,
        submitted_order_count: 1,
        warn_order_plan_count: 1,
      }),
    ).toEqual([
      {
        title: "有交易计划等待预检查",
        description: "2 个计划需要完成交易前风控检查，检查通过后再进入人工确认。",
        label: "交易计划",
        actionLabel: "去执行预检查",
        tone: "degraded",
        href: "/trading/plans",
      },
      {
        title: "有预警计划需要说明",
        description: "1 个计划触发预警，需补充理由或主动拒绝。",
        label: "预警",
        actionLabel: "去说明预警计划",
        tone: "degraded",
        href: "/trading/plans",
      },
      {
        title: "有订单等待执行跟踪",
        description: "1 笔订单已提交，需跟踪成交、撤单或异常回报。",
        label: "订单执行",
        actionLabel: "去跟踪订单",
        tone: "neutral",
        href: "/trading/execution",
      },
      {
        title: "交易数据质量需要确认",
        description: "1 个数据质量问题可能影响交易判断，先处理后再批准计划。",
        label: "数据质量",
        actionLabel: "去处理数据质量",
        tone: "degraded",
        href: "/data/quality",
      },
    ]);
  });
});
