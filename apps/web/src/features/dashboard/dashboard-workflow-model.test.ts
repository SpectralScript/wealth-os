import { describe, expect, it } from "vitest";

import type { DataOverviewRead } from "@/types/datahub";
import type { TradingOverviewRead } from "@/types/trading";

import type { DashboardSnapshot } from "./dashboard-action-model";
import { buildDashboardWorkflow } from "./dashboard-workflow-model";

const baseSnapshot: DashboardSnapshot = {
  data: null,
  errors: [],
  research: null,
  review: null,
  settings: null,
  signals: [],
  trading: null,
};

function dataOverview(input: {
  configured?: boolean;
  issues?: number;
  ready?: number;
}): DataOverviewRead {
  const issues = input.issues ?? 0;
  return {
    datasets: [],
    dimensions: [
      {
        code: "market",
        description: "行情数据",
        items: [
          {
            cadence: "daily",
            can_sync: Boolean(input.configured),
            code: "cn_a_daily_bars",
            dataset_codes: ["cn_a_daily_bars"],
            dataset_names: ["A 股日 K"],
            description: "A 股日 K",
            fallback_provider_codes: [],
            fallback_provider_names: [],
            importance: "core",
            latest_job: null,
            latest_updated_at: null,
            name: "A 股日 K",
            open_quality_issue_count: issues,
            primary_key: ["symbol", "trade_date"],
            primary_provider_code: input.configured ? "tushare" : null,
            primary_provider_name: input.configured ? "Tushare" : null,
            provider_mappings: [],
            quality_summary: {
              affected_datasets: issues ? ["cn_a_daily_bars"] : [],
              affected_symbols: issues ? ["600000.SS"] : [],
              blocking: issues > 0,
              issue_types: issues ? ["missing_value"] : [],
              latest_issue_at: issues ? "2026-05-15T15:00:00Z" : null,
              open_issue_count: issues,
              suggested_action: issues ? "sync" : "none",
              worst_severity: issues ? "high" : null,
            },
            recommended_action: input.configured ? "sync" : "configure_source",
            recommended_action_label: input.configured ? "补跑同步" : "配置主源",
            recommended_action_reason: input.configured ? "补齐行情缺口。" : "先配置主数据源。",
            schema_fields: [],
            schema_version: "v1",
            source_health_summary: input.configured ? "主源可用" : "尚未配置主源",
            sources: [],
            status: issues ? "degraded" : input.ready ? "ready" : "not_configured",
            status_reason: issues ? "存在质量问题。" : "等待同步。",
            sync_disabled_reason: input.configured ? null : "请先配置主数据源。",
            time_field: "trade_date",
            update_frequency: "日频",
            update_trigger: "manual_or_schedule",
          },
        ],
        name: "行情",
      },
    ],
    summary: {
      data_dimension_count: 1,
      data_source_count: input.configured ? 1 : 0,
      dataset_count: 1,
      degraded_dataset_count: issues ? 1 : 0,
      failed_dataset_count: 0,
      open_quality_issue_count: issues,
      ready_dataset_count: input.ready ?? 0,
      running_job_count: 0,
      stale_dataset_count: 0,
    },
  };
}

function tradingOverview(summary: Partial<TradingOverviewRead["summary"]> = {}): TradingOverviewRead {
  return {
    context: {
      account_id: summary.account_count === 0 ? null : "account-1",
      broker_type: "simulated",
      environment: "sandbox",
      portfolio_id: summary.account_count === 0 ? null : "portfolio-1",
      trade_date: "2026-05-20",
    },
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
  } as TradingOverviewRead;
}

describe("dashboard workflow model", () => {
  it("新用户先配置数据，同时提供可独立完成的模拟账本初始化", () => {
    const workflow = buildDashboardWorkflow({
      ...baseSnapshot,
      data: dataOverview({ configured: false }),
      trading: tradingOverview({ account_count: 0, portfolio_count: 0 }),
    });

    expect(workflow.currentStep).toMatchObject({
      key: "data",
      actionLabel: "配置主数据源",
      href: "/data/sources",
      status: "action",
    });
    expect(workflow.steps.find((step) => step.key === "ledger")).toMatchObject({
      actionType: "portfolio-setup",
      actionLabel: "创建模拟账本",
      status: "action",
    });
    expect(workflow.steps.find((step) => step.key === "research")).toMatchObject({
      status: "waiting",
      statusLabel: "等待数据",
    });
  });

  it("数据和账本就绪后把研究证据缺口设为下一步", () => {
    const workflow = buildDashboardWorkflow({
      ...baseSnapshot,
      data: dataOverview({ configured: true, ready: 1 }),
      research: {
        marketCount: 1,
        instrumentCount: 8,
        watchlistItemCount: 2,
        strategyCount: 1,
        backtestCount: 0,
      },
      trading: tradingOverview(),
    });

    expect(workflow.completedCount).toBe(2);
    expect(workflow.currentStep).toMatchObject({
      key: "research",
      actionLabel: "运行策略验证",
      evidence: "1 个策略，尚无回测证据。",
    });
  });

  it("数据质量影响开放计划时将交易步骤标记为阻断并提升为当前任务", () => {
    const workflow = buildDashboardWorkflow({
      ...baseSnapshot,
      data: dataOverview({ configured: true, issues: 2, ready: 1 }),
      trading: tradingOverview({ open_order_plan_count: 1 }),
    });

    expect(workflow.currentStep).toMatchObject({
      key: "risk",
      actionLabel: "先修复数据",
      status: "blocked",
      evidence: "2 个数据质量问题阻止新计划推进。",
    });
  });

  it("紧急停止启用时优先处理交易安全门", () => {
    const workflow = buildDashboardWorkflow({
      ...baseSnapshot,
      data: dataOverview({ configured: true, ready: 1 }),
      trading: tradingOverview({ emergency_stop_active: true }),
    });

    expect(workflow.currentStep).toMatchObject({
      key: "risk",
      status: "blocked",
      statusLabel: "安全阻断",
      href: "/settings/trading-access",
    });
    expect(workflow.steps.find((step) => step.key === "execution")).toMatchObject({
      status: "blocked",
      statusLabel: "禁止执行",
    });
  });
});
