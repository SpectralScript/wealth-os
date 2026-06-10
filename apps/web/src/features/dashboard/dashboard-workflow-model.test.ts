import { describe, expect, it } from "vitest";

import type { DashboardSnapshot } from "./dashboard-action-model";
import { buildDashboardWorkflowSteps } from "./dashboard-workflow-model";

const baseSnapshot: DashboardSnapshot = {
  data: null,
  errors: [],
  review: null,
  settings: null,
  signals: null,
  trading: null,
};

describe("dashboard workflow model", () => {
  it("数据质量阻塞交易计划时把流程入口指向最紧急数据项", () => {
    const steps = buildDashboardWorkflowSteps({
      ...baseSnapshot,
      data: {
        datasets: [],
        dimensions: [
          {
            code: "fundamental",
            description: "财务与基本面数据",
            items: [
              {
                cadence: "quarterly",
                can_sync: true,
                code: "financial_indicator",
                dataset_codes: ["financial_indicator"],
                dataset_names: ["财务指标"],
                description: "财务指标",
                fallback_provider_codes: [],
                fallback_provider_names: [],
                importance: "core",
                latest_job: null,
                latest_updated_at: null,
                name: "财务指标",
                open_quality_issue_count: 2,
                primary_key: ["symbol", "period"],
                primary_provider_code: "tushare",
                primary_provider_name: "Tushare",
                provider_mappings: [],
                quality_summary: {
                  affected_datasets: ["financial_indicator"],
                  affected_symbols: ["600000.SS"],
                  blocking: true,
                  issue_types: ["missing_value"],
                  latest_issue_at: "2026-05-15T15:00:00Z",
                  open_issue_count: 2,
                  suggested_action: "sync",
                  worst_severity: "high",
                },
                recommended_action: "sync",
                recommended_action_label: "补跑同步",
                recommended_action_reason: "先补齐财务指标缺口，再确认研究信号。",
                schema_fields: [],
                schema_version: "v1",
                source_health_summary: "主源可用",
                sources: [],
                status: "degraded",
                status_reason: "存在待处理质量问题。",
                sync_disabled_reason: null,
                time_field: "period",
                update_frequency: "季频",
                update_trigger: "manual_or_schedule",
              },
            ],
            name: "基本面",
          },
        ],
        summary: {
          data_dimension_count: 1,
          data_source_count: 1,
          dataset_count: 1,
          degraded_dataset_count: 1,
          failed_dataset_count: 0,
          open_quality_issue_count: 2,
          ready_dataset_count: 0,
          running_job_count: 0,
          stale_dataset_count: 0,
        },
      },
      trading: {
        summary: {
          open_order_plan_count: 1,
        },
      } as DashboardSnapshot["trading"],
    });

    expect(steps.find((step) => step.title === "暂缓交易计划")).toMatchObject({
      description: "先处理 2 个数据质量问题，再推进计划。",
      href: "/data/items/financial_indicator",
      iconKey: "plan",
    });
  });
});
