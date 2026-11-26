import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";

import { StrategyResultFacts } from "./strategy-result-facts";

const result = {
  contract: "wealth-os.strategy-result/v1",
  technical_run_id: "runner-proof",
  logical_time: "2026-11-25T12:00:00Z",
  fingerprint: { input_bindings_hash: "dataset-proof", environment_hash: "environment-proof" },
};

it("保留目标值原精度，并同时展示技术运行与研究信号", () => {
  render(<StrategyResultFacts value={{
    ...result,
    technical_status: "succeeded",
    signals: [{
      signal_id: "signal-proof", decision_index: 0, effective_at: result.logical_time,
      kind: "target_weights", reason: null, targets: { "600000.SH": "0.0000000000001" },
    }],
    failure: null,
  }} />);
  expect(screen.getByText("技术执行成功")).toBeTruthy();
  expect(screen.getByText("runner-proof")).toBeTruthy();
  const table = screen.getByRole("table", { name: "研究信号" });
  expect(within(table).getByText("目标权重")).toBeTruthy();
  expect(within(table).getByText("0.0000000000001")).toBeTruthy();
});

it("单独显示 Runner 失败，不呈现原异常或空信号表", () => {
  render(<StrategyResultFacts value={{
    ...result, technical_status: "failed", signals: [],
    failure: { code: "strategy_execution_failed", stage: "strategy_call", message: "原异常" },
  }} />);
  expect(screen.getByText("技术执行失败")).toBeTruthy();
  expect(screen.getByText("strategy_execution_failed · strategy_call")).toBeTruthy();
  expect(screen.queryByText("原异常")).toBeNull();
  expect(screen.queryByRole("table")).toBeNull();
});

it("研究信号按页展示，原始值、单位和证据保持一致", () => {
  const signals = Array.from({ length: 11 }, (_, index) => ({
    signal_id: `evidence-${index}`, effective_at: "2026-11-25T00:00:00Z",
    kind: "target_quantities", reason: "<strong>仅作为策略说明</strong>", targets: { "600000.SH": `${index}.0000` },
  }));
  render(<StrategyResultFacts value={{
    contract: result.contract, record_hash: "fixture", technical_status: "succeeded",
    fingerprint: {}, signals,
  }} />);
  const table = screen.getByRole("table", { name: "研究信号" });
  expect(within(table).getAllByRole("row")).toHaveLength(11);
  expect(within(table).getAllByText("资产数量单位")).toHaveLength(10);
  expect(within(table).getAllByText("<strong>仅作为策略说明</strong>")).toHaveLength(10);
  expect(table.querySelector("strong")).toBeNull();
  expect(within(table).queryByText("evidence-10")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  expect(within(table).getByText("evidence-10")).toBeTruthy();
  expect(within(table).getByText("10.0000")).toBeTruthy();
  expect(within(table).queryByText("evidence-0")).toBeNull();
});
