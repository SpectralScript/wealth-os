import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorValuesPanel } from "./factor-values-panel";

const getFactorValues = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api/data-platform", () => ({
  DataPlatformClient: class {
    getFactorValues = getFactorValues;
  },
}));

vi.mock("./factor-value-plot", () => ({
  FactorValuePlot: ({ rows }: { rows: OpenApiSchemas["FactorValueRowRead"][] }) => (
    <output aria-label="绘制的数据">{JSON.stringify(rows.map(({ value }) => value))}</output>
  ),
}));

it("图表和分页明细使用同一切片并保留零、缺失和公共覆盖", async () => {
  const rows = Array.from({ length: 12 }, (_, index) => ({
    sample_date: `2026-09-${String(10 + index).padStart(2, "0")}`,
    entity_id: "000001.SZ",
    value: index === 11 ? null : index,
    feature_known_at: "2026-09-15T08:00:00Z",
    feature_status: index === 11 ? "missing_or_insufficient_history" : "available",
    dataset_eligible: index !== 11,
    exclusion_reasons: index === 11 ? ["book_to_price:unavailable"] : [],
  }));
  getFactorValues.mockResolvedValue({
    configuration_id: "config", configuration_hash: "config-hash", dataset_id: "dataset-id",
    snapshot_id: "snapshot-id", feature_versions: ["version-id"], factor: "book_to_price",
    definition_hash: "definition-id", source_identity: "source-id", history_mode: "current_restated",
    policy_hash: "strategy-id", coverage: [{ year: 2026, feature: "book_to_price", expected: 12,
      available: 11, missing: 1, not_known: 0, duplicate: 0, coverage: 11 / 12 }],
    dataset_ready: false, readiness_blockers: ["有 1 个样本不满足条件"],
    readiness_warnings: [], unit: null, start: "2026-09-10", end: "2026-09-22",
    symbols: ["000001.SZ"], rows,
  } satisfies OpenApiSchemas["FactorValuesRead"]);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <FactorValuesPanel token="token" owner="owner" configuration="config" factor="book_to_price" />
    </QueryClientProvider>,
  );
  const table = await screen.findByRole("table", { name: "因子值明细" });
  expect(within(table).getByText("0")).toBeTruthy();
  expect(within(table).getAllByRole("row")).toHaveLength(11);
  expect((await screen.findByLabelText("绘制的数据")).textContent).toBe("[0,1,2,3,4,5,6,7,8,9,10,null]");
  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  expect(within(table).getAllByRole("row")).toHaveLength(3);
  expect(within(table).getByText("缺失或历史不足")).toBeTruthy();
  expect(within(table).getAllByText("2026-09-15 08:00:00")).toHaveLength(2);
  fireEvent.click(screen.getByRole("checkbox", { name: "仅看无可用值" }));
  expect(within(table).getAllByRole("row")).toHaveLength(2);
  expect(screen.getByText("该切片没有可绘制的值")).toBeTruthy();
  expect(screen.getByText("11/12（91.67%）")).toBeTruthy();
  expect(screen.getByText("库未声明")).toBeTruthy();
  expect(getFactorValues).toHaveBeenCalledTimes(1);
});
