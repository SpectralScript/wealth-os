import { describe, expect, it } from "vitest";

import type { DataDimensionItemRead } from "@/types/datahub";
import type { DataOverviewRead } from "@/types/datahub";
import type { ReviewOverviewRead } from "@/types/review";
import type { SettingsOverviewRead } from "@/types/settings";
import type { SignalRead } from "@/types/strategy";
import type { TradingOverviewRead } from "@/types/trading";

import {
  buildDashboardPriorityItems,
  buildDashboardVerdict,
  type DashboardSnapshot,
} from "./dashboard-action-model";

type DataOverviewFixture = Omit<Partial<DataOverviewRead>, "summary"> & {
  summary?: Partial<DataOverviewRead["summary"]>;
};

const baseSnapshot: DashboardSnapshot = {
  data: null,
  errors: [],
  review: null,
  signals: null,
  settings: null,
  trading: null,
};

function tradingSummary(summary: Partial<TradingOverviewRead["summary"]>): TradingOverviewRead {
  return {
    broker_status: { connections: [], emergency_stop_active: false, live_trading_enabled: false, safety_switches: [] },
    pending_actions: [],
    summary: {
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
      position_count: 0,
      risk_check_count: 0,
      submitted_order_count: 0,
      trade_count: 0,
      warn_order_plan_count: 0,
      ...summary,
    },
  } as unknown as TradingOverviewRead;
}

function settingsSummary(summary: Partial<SettingsOverviewRead["summary"]>): SettingsOverviewRead {
  return {
    summary: {
      active_account_count: 1,
      active_session_count: 1,
      broker_connection_count: 1,
      emergency_stop_active: false,
      live_trading_enabled: false,
      system_issue_count: 0,
      ...summary,
    },
  } as SettingsOverviewRead;
}

function reviewOverview(overview: Partial<ReviewOverviewRead>): ReviewOverviewRead {
  return {
    daily_review_count: 0,
    latest_performance_date: null,
    open_action_item_count: 0,
    performance_point_count: 0,
    trade_count: 0,
    total_realized_pnl: 0,
    trade_review_count: 0,
    win_rate: 0,
    ...overview,
  } as ReviewOverviewRead;
}

function dataOverview({ summary, ...overview }: DataOverviewFixture): DataOverviewRead {
  return {
    datasets: [],
    dimensions: [],
    summary: {
      data_dimension_count: 0,
      data_source_count: 0,
      dataset_count: 0,
      degraded_dataset_count: 0,
      failed_dataset_count: 0,
      open_quality_issue_count: 0,
      ready_dataset_count: 0,
      running_job_count: 0,
      stale_dataset_count: 0,
      ...summary,
    },
    ...overview,
  };
}

function signal(signal: Partial<SignalRead>): SignalRead {
  return {
    confidence: "0.72",
    created_at: "2026-05-15T15:00:00Z",
    details: {},
    direction: "buy",
    expires_at: null,
    id: "signal-1",
    market: "CN",
    reason: "突破近 20 日高点。",
    signal_date: "2026-05-15",
    signal_type: "strategy_signal",
    status: "active",
    strategy_code: "simple_momentum",
    strategy_run_id: "run-1",
    strategy_version: "v1",
    strategy_version_id: "version-1",
    symbol: "600000.SS",
    ...signal,
  } satisfies SignalRead;
}

function dataDimensionItem(item: Partial<DataDimensionItemRead>): DataDimensionItemRead {
  return {
    cadence: "daily",
    can_sync: true,
    code: "price_volume",
    dataset_codes: ["daily_bar"],
    dataset_names: ["日线行情"],
    description: "日线行情数据",
    fallback_provider_codes: [],
    fallback_provider_names: [],
    importance: "core",
    latest_job: null,
    latest_updated_at: null,
    name: "行情量价",
    open_quality_issue_count: 0,
    primary_key: ["symbol", "trade_date"],
    primary_provider_code: "tushare",
    primary_provider_name: "Tushare",
    provider_mappings: [],
    quality_summary: {
      affected_datasets: [],
      affected_symbols: [],
      blocking: false,
      issue_types: [],
      latest_issue_at: null,
      open_issue_count: 0,
      suggested_action: "暂无待处理质量问题。",
      worst_severity: null,
    },
    recommended_action: "ready",
    recommended_action_label: "保持更新",
    recommended_action_reason: "数据状态正常。",
    schema_fields: [],
    schema_version: "v1",
    source_health_summary: "数据源正常",
    sources: [],
    status: "ready",
    status_reason: "数据可用。",
    sync_disabled_reason: null,
    time_field: "trade_date",
    update_frequency: "每日收盘后",
    update_trigger: "manual_or_schedule",
    ...item,
  };
}

describe("dashboard action model", () => {
  it("按真实交易安全、数据、风控和系统顺序生成今日优先队列", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      data: dataOverview({ summary: { open_quality_issue_count: 3, running_job_count: 0 } }),
      settings: settingsSummary({ live_trading_enabled: true, system_issue_count: 1 }),
      trading: tradingSummary({ pending_risk_count: 2, warn_order_plan_count: 1 }),
    });

    expect(items).toEqual([
      {
        title: "实盘权限已开启",
        description: "确认券商连接、交易保护和账户边界，避免在未核验状态下提交真实委托。",
        href: "/settings/trading-access",
        tone: "degraded",
        label: "实盘权限",
        actionLabel: "去核验实盘权限",
      },
      {
        title: "数据质量存在待处理事项",
        description: "3 个质量问题可能影响研究、交易或复盘口径，先修复后再确认交易计划。",
        href: "/data/items",
        tone: "degraded",
        label: "数据",
        actionLabel: "去处理数据质量",
      },
      {
        title: "有交易计划等待预检查",
        description: "2 个计划需要完成交易前风控检查，检查通过后再进入人工确认。",
        href: "/trading/plans",
        tone: "degraded",
        label: "交易计划",
        actionLabel: "去执行预检查",
      },
      {
        title: "有预警计划需要说明",
        description: "1 个计划触发预警，需补充理由或主动拒绝。",
        href: "/trading/plans",
        tone: "degraded",
        label: "预警",
        actionLabel: "去说明预警计划",
      },
      {
        title: "系统运行事项需要确认",
        description: "1 个运行组件存在待处理状态，先检查数据保存、备份保护和服务可用性。",
        href: "/settings/system",
        tone: "degraded",
        label: "系统运行",
        actionLabel: "去检查系统运行",
      },
    ]);
  });

  it("把紧急停止和缺少交易连接列为最高优先级安全事项", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      settings: settingsSummary({ broker_connection_count: 0, emergency_stop_active: true }),
    });

    expect(items.slice(0, 2)).toEqual([
      {
        title: "交易安全门已启用",
        description: "紧急停止正在阻断下单路径，先确认触发原因、影响范围和恢复条件。",
        href: "/settings/trading-access",
        tone: "failed",
        label: "安全门",
        actionLabel: "去处理安全门",
      },
      {
        title: "尚未配置交易连接",
        description: "先建立模拟或实盘券商连接，再把研究信号、风控检查和交易执行串起来。",
        href: "/settings/trading-access",
        tone: "neutral",
        label: "交易接入",
        actionLabel: "去配置交易连接",
      },
    ]);
  });

  it("复用设置模型把交易安全门纳入首页安全事项", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      settings: settingsSummary({ emergency_stop_active: true }),
    });

    expect(items).toEqual([
      {
        title: "交易安全门已启用",
        description: "紧急停止正在阻断下单路径，先确认触发原因、影响范围和恢复条件。",
        href: "/settings/trading-access",
        tone: "failed",
        label: "安全门",
        actionLabel: "去处理安全门",
      },
    ]);
  });

  it("把缺少账本账户列为首页交易前准备事项", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      settings: settingsSummary({ active_account_count: 0 }),
      trading: tradingSummary({ account_count: 0 }),
    });

    expect(items).toEqual([
      {
        title: "尚未建立账本账户",
        description: "缺少可用于下单前核对现金、持仓和账户边界的账本账户，先补齐账户与持仓证据。",
        href: "/settings/trading-access",
        tone: "neutral",
        label: "账本账户",
        actionLabel: "去核对账户边界",
      },
    ]);
  });

  it("把复盘待闭环动作直接指向复盘记录工作台", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      review: reviewOverview({
        daily_review_count: 1,
        latest_performance_date: "2026-06-03",
        open_action_item_count: 2,
      }),
    });

    expect(items).toEqual([
      {
        title: "复盘改进动作尚未闭环",
        description: "2 个改进动作需要跟进，避免同类问题在下一次交易中重复出现。",
        href: "/reviews/journal",
        tone: "degraded",
        label: "复盘",
        actionLabel: "去闭环复盘动作",
      },
    ]);
  });

  it("把复盘覆盖缺口纳入首页收盘闭环入口", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      review: reviewOverview({
        daily_review_count: 0,
        latest_performance_date: null,
        open_action_item_count: 0,
        trade_count: 2,
        trade_review_count: 0,
      }),
    });

    expect(items).toEqual([
      {
        title: "本期尚未形成每日复盘",
        description: "先补一条每日复盘，把市场判断、执行纪律和改进动作记录下来。",
        href: "/reviews/journal",
        tone: "degraded",
        label: "每日复盘",
        actionLabel: "去补每日复盘",
      },
      {
        title: "本期交易归因尚未覆盖",
        description: "把最近成交补充交易逻辑、执行偏差和归因结论，避免只看盈亏。",
        href: "/reviews/trades",
        tone: "degraded",
        label: "交易归因",
        actionLabel: "去补交易归因",
      },
      {
        title: "缺少绩效分析基准",
        description: "先生成或同步绩效数据，再判断本期收益是否来自计划内行为。",
        href: "/reviews/performance",
        tone: "neutral",
        label: "绩效分析",
        actionLabel: "去生成绩效基准",
      },
    ]);
  });

  it("复用复盘模型把错误沉淀纳入首页收盘闭环入口", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      review: reviewOverview({
        daily_review_count: 1,
        latest_performance_date: "2026-06-03",
        mistake_count: 3,
        open_action_item_count: 0,
        trade_count: 2,
        trade_review_count: 2,
      }),
    });

    expect(items).toEqual([
      {
        title: "本期错误沉淀需要复查",
        description: "3 条错误记录已沉淀，建议回看错误类型和触发场景，确认下期交易前检查是否需要调整。",
        href: "/reviews/trades",
        tone: "neutral",
        label: "错误沉淀",
        actionLabel: "去复查错误",
      },
    ]);
  });

  it("复用研究模型把活跃信号纳入首页优先队列", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      signals: [signal({ id: "signal-active" }), signal({ id: "signal-expired", status: "expired" })],
    });

    expect(items).toEqual([
      {
        title: "有策略信号等待研究确认",
        description: "1 条活跃信号需要确认置信度、标的画像和交易前约束。",
        href: "/research/signal-desk?signal_id=signal-active",
        tone: "degraded",
        label: "信号确认",
        actionLabel: "去确认信号",
      },
    ]);
  });

  it("把已提交订单纳入首页执行跟踪入口", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      trading: tradingSummary({ submitted_order_count: 2 }),
    });

    expect(items).toEqual([
      {
        title: "有订单等待执行跟踪",
        description: "2 笔订单已提交，需跟踪成交、撤单或异常回报。",
        href: "/trading/execution",
        tone: "neutral",
        label: "订单执行",
        actionLabel: "去跟踪订单",
      },
    ]);
  });

  it("复用交易模型把后端交易待办纳入首页优先队列", () => {
    const trading = tradingSummary({});
    trading.pending_actions = [
      {
        action_type: "trade_review_required",
        description: "成交后需要补齐交易归因。",
        severity: "info",
        subject_id: "trade-1",
        subject_type: "trade",
        title: "成交需要补充复盘",
      },
    ];

    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      trading,
    });

    expect(items).toEqual([
      {
        title: "成交需要补充复盘",
        description: "成交后需要补齐交易归因。",
        href: "/reviews/trades?trade_id=trade-1",
        tone: "neutral",
        label: "跟踪",
        actionLabel: "去补充交易归因",
      },
    ]);
  });

  it("把交易摘要中的数据质量问题纳入首页交易前检查入口", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      trading: tradingSummary({ open_data_quality_issue_count: 1 }),
    });

    expect(items).toEqual([
      {
        title: "交易数据质量需要确认",
        description: "1 个数据质量问题可能影响交易判断，先处理后再批准计划。",
        href: "/data/items",
        tone: "degraded",
        label: "数据质量",
        actionLabel: "去处理数据质量",
      },
    ]);
  });

  it("把数据质量待办直接指向受影响的数据项", () => {
    const items = buildDashboardPriorityItems({
      ...baseSnapshot,
      data: dataOverview({
        datasets: [],
        dimensions: [
          {
            code: "market",
            description: "行情与财务数据",
            items: [
              dataDimensionItem({ code: "price_volume", name: "行情量价" }),
              dataDimensionItem({
                code: "financial_indicator",
                dataset_codes: ["financial_indicator"],
                dataset_names: ["财务指标"],
                name: "财务指标",
                open_quality_issue_count: 2,
                quality_summary: {
                  affected_datasets: ["financial_indicator"],
                  affected_symbols: ["600000.SS"],
                  blocking: true,
                  issue_types: ["missing_value"],
                  latest_issue_at: "2026-05-15T15:00:00Z",
                  open_issue_count: 2,
                  suggested_action: "先补齐财务指标缺口，再确认研究信号。",
                  worst_severity: "high",
                },
                recommended_action_label: "补跑同步",
                recommended_action_reason: "先补齐财务指标缺口，再确认研究信号。",
              }),
            ],
            name: "核心数据",
          },
        ],
        summary: { open_quality_issue_count: 2, running_job_count: 0 },
      }),
    });

    expect(items).toEqual([
      {
        title: "先处理质量问题，再补跑关联同步数据。",
        description: "先补齐财务指标缺口，再确认研究信号。",
        href: "/data/items/financial_indicator",
        tone: "degraded",
        label: "补跑同步",
        actionLabel: "去补跑同步",
      },
    ]);
  });

  it("根据优先队列和局部错误生成今日推进判断", () => {
    expect(buildDashboardVerdict(baseSnapshot)).toEqual({
      tone: "ok",
      label: "可以按流程推进",
      description: "暂无必须立即处理的阻断项，可按数据、风险、计划、复盘顺序推进。",
    });

    expect(
      buildDashboardVerdict({
        ...baseSnapshot,
        errors: ["数据概览加载失败：网络异常"],
      }),
    ).toEqual({
      tone: "degraded",
      label: "先处理待办",
      description: "今天可以继续推进，但建议按优先级先处理数据、风控和复盘事项。",
    });

    expect(
      buildDashboardVerdict({
        ...baseSnapshot,
        trading: tradingSummary({ emergency_stop_active: true }),
      }),
    ).toEqual({
      tone: "failed",
      label: "先暂停交易动作",
      description: "存在高优先级安全约束，先处理阻断项，再进入计划确认或订单执行。",
    });
  });
});
