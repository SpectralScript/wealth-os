import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { QlibWorkflowRead } from "@/types/backtest";

import { QlibWorkflowPanel } from "./qlib-workflow-panel";

describe("QlibWorkflowPanel", () => {
  it("阻止单标的横截面研究，并提交严格受控的工作流契约", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <QlibWorkflowPanel
        defaultEndDate="2026-05-15"
        defaultMarket="CN"
        defaultSymbols="600000.SS"
        disabled={false}
        isRunning={false}
        onSubmit={onSubmit}
        result={null}
      />,
    );

    fireEvent.click(
      screen.getByRole("button", { name: "运行 Qlib 原生工作流" }),
    );
    expect(
      await screen.findByText("Qlib 横截面研究至少需要 2 个具有永久证券身份的标的。"),
    ).toBeTruthy();

    fireEvent.change(screen.getByLabelText("研究标的"), {
      target: { value: "600000.SS, 000001.SZ, 600036.SS" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "运行 Qlib 原生工作流" }),
    );

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        market: "CN",
        symbols: ["600000.SS", "000001.SZ", "600036.SS"],
        model: "linear_ridge",
        model_parameters: { alpha: 1, fit_intercept: false },
        feature_set: "wealthquant_price_volume_v1",
        label_horizon_sessions: 1,
        purge_sessions: 3,
        seed: 42,
        data_items: ["cn_a_daily_bars"],
      }),
    );
    const payload = onSubmit.mock.calls[0][0];
    expect(payload.start_date <= payload.train.start_date).toBe(true);
    expect(payload.train.end_date < payload.valid.start_date).toBe(true);
    expect(payload.valid.end_date < payload.test.start_date).toBe(true);
    expect(payload.test.end_date).toBe("2026-05-15");
  });

  it("展示预测、分段、Recorder 证据与研究边界", () => {
    render(
      <QlibWorkflowPanel
        defaultEndDate="2026-05-15"
        defaultMarket="CN"
        defaultSymbols="600000.SS, 000001.SZ"
        disabled={false}
        isRunning={false}
        onSubmit={vi.fn()}
        result={workflowResult()}
      />,
    );

    expect(screen.getByText("仅供研究复核")).toBeTruthy();
    expect(
      screen.getByText(
        "DatasetH → LinearModel → QlibRecorder → SignalRecord",
      ),
    ).toBeTruthy();
    expect(screen.getByText("pred.pkl")).toBeTruthy();
    expect(screen.getByText("原生 Qlib 运行不能直接晋级策略。")).toBeTruthy();
    expect(screen.getByText("0.0412")).toBeTruthy();
  });
});

function workflowResult(): QlibWorkflowRead {
  return {
    id: "qlib-run-1",
    name: "Qlib Ridge 因子研究",
    status: "completed",
    engine: "microsoft_qlib_native_v0.9.7",
    contract: "wealthquant.qlib-native-workflow.v1",
    market: "CN",
    symbols: ["600000.SS", "000001.SZ"],
    start_date: "2024-01-01",
    end_date: "2026-05-15",
    data_items: ["cn_a_daily_bars"],
    data_dependencies: [],
    model: "linear_ridge",
    model_parameters: { alpha: 1, fit_intercept: false },
    feature_set: "wealthquant_price_volume_v1",
    feature_definitions: [
      { code: "return_1", name: "1 日收益", formula: "close / Ref(close, 1) - 1" },
    ],
    label_definition: { horizon_sessions: 1 },
    segments: {
      train: {
        observed_start: "2024-02-01",
        observed_end: "2025-05-01",
        trading_date_count: 300,
        row_count: 600,
      },
      valid: {
        observed_start: "2025-05-12",
        observed_end: "2025-11-01",
        trading_date_count: 120,
        row_count: 240,
      },
      test: {
        observed_start: "2025-11-12",
        observed_end: "2026-05-15",
        trading_date_count: 120,
        row_count: 240,
      },
    },
    metrics: {
      prediction_count: 240,
      prediction_date_count: 120,
      test_ic_mean: 0.0412,
      test_rank_ic_mean: 0.0388,
      label_ready_count: 238,
      feature_count: 9,
    },
    qlib_recorder: {
      qlib_version: "0.9.7",
      artifacts: ["params.pkl", "pred.pkl", "label.pkl"],
      workflow_components: [
        "DatasetH",
        "LinearModel",
        "QlibRecorder",
        "SignalRecord",
      ],
    },
    model_state: {},
    records: [],
    findings: [
      {
        rule_code: "qlib_native_requires_follow_up_validation",
        category: "promotion",
        severity: "warning",
        status: "review",
        actual: false,
        threshold: true,
        message: "原生 Qlib 运行不能直接晋级策略。",
      },
    ],
    promotion_eligible: false,
    summary: "Qlib 原生 linear_ridge 工作流完成。",
    disclosure: "系统会覆盖外部标签并重算正式下一交易日收益。",
  };
}
