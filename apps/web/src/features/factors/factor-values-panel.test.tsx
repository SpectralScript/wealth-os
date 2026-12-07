import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { ApiClientError } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorValuesPanel } from "./factor-values-panel";

const getFactorValues = vi.hoisted(() => vi.fn());

beforeEach(() => { getFactorValues.mockReset(); });

vi.mock("@/lib/api/data-platform", () => ({
  DataPlatformClient: class {
    getFactorValues = getFactorValues;
  },
}));

vi.mock("./factor-value-plot", () => ({
  FactorValuePlot: ({ rows, lines, pointsScale }: {
    rows: OpenApiSchemas["FactorValueRowRead"][];
    lines?: { name: string; rows: OpenApiSchemas["FactorValueRowRead"][] }[];
    pointsScale?: boolean;
  }) => (
    <>
      <output aria-label="绘制的数据">{JSON.stringify(rows.map(({ value }) => value))}</output>
      <output aria-label="绘制的序列">{JSON.stringify(lines?.map((line) => [line.name, line.rows.map(({ value }) => value)]))}</output>
      {pointsScale ? <output aria-label="RSI 刻度">0–100</output> : null}
    </>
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
  const distribution = within(screen.getByRole("figure", { name: "因子值频数直方图" }));
  expect(screen.getByText("中位数").nextElementSibling?.textContent).toBe("5");
  expect(screen.getByText("无可用值").nextElementSibling?.textContent).toBe("1");
  const bins = distribution.getAllByRole("button");
  fireEvent.click(bins[0]);
  expect(within(table).getByText("0")).toBeTruthy();
  expect(within(table).getAllByRole("row")).toHaveLength(2);
  fireEvent.click(bins.at(-1)!);
  expect(within(table).getByText("10")).toBeTruthy();
  expect(within(table).getAllByRole("row")).toHaveLength(2);
  fireEvent.click(screen.getByRole("button", { name: "查看筛选明细" }));
  expect(document.activeElement).toBe(screen.getByRole("heading", { name: "因子值明细" }));
  fireEvent.click(screen.getByRole("button", { name: "清除区间筛选" }));
  expect(within(table).getAllByRole("row")).toHaveLength(11);
  fireEvent.click(screen.getByRole("button", { name: "下一页" }));
  expect(within(table).getAllByRole("row")).toHaveLength(3);
  expect(within(table).getByText("缺失或历史不足")).toBeTruthy();
  expect(within(table).getAllByText("2026-09-15 08:00:00")).toHaveLength(2);
  fireEvent.keyDown(screen.getByRole("combobox", { name: "数值图表" }), { key: "ArrowDown" });
  fireEvent.click(await screen.findByRole("option", { name: "按证券散点" }));
  expect((await screen.findByLabelText("绘制的数据")).textContent).toBe("[0,1,2,3,4,5,6,7,8,9,10,null]");
  fireEvent.click(screen.getByRole("checkbox", { name: "仅看无可用值" }));
  expect(within(table).getAllByRole("row")).toHaveLength(2);
  expect(screen.getByText("该切片没有可绘制的值")).toBeTruthy();
  expect(screen.getByText("11/12（91.67%）")).toBeTruthy();
  expect(screen.getByText("库未声明")).toBeTruthy();
  expect(getFactorValues).toHaveBeenCalledTimes(1);
});

it("价格和均线使用同一快照，RSI20 使用独立刻度", async () => {
  const rows = [
    { sample_date: "2026-08-13", entity_id: "000423.SZ", value: 60.25, feature_status: "available", feature_known_at: "2026-08-13T15:59:59Z", dataset_eligible: true, exclusion_reasons: [] },
    { sample_date: "2026-08-17", entity_id: "000423.SZ", value: null, feature_status: "missing_or_insufficient_history", feature_known_at: null, dataset_eligible: false, exclusion_reasons: ["sma_20d:unavailable"] },
  ];
  const response = {
    configuration_id: "config", configuration_hash: "config-hash", dataset_id: "same-dataset",
    snapshot_id: "same-snapshot", feature_versions: ["sma-version"], factor: "sma_20d",
    definition_hash: "sma-definition", source_identity: "source-id", history_mode: "current_restated",
    policy_hash: "policy", coverage: [], dataset_ready: false, readiness_blockers: [], readiness_warnings: [],
    unit: "CNY/share", start: "2026-08-01", end: "2026-08-28", symbols: ["000423.SZ"], rows,
    overlay: {
      name: "adjusted_close_price", definition_hash: "price-definition", feature_versions: ["price-version"],
      unit: "CNY/share", rows: [{ ...rows[0], value: 65.75 }, rows[1]],
    },
  } satisfies OpenApiSchemas["FactorValuesRead"];
  getFactorValues.mockResolvedValueOnce(response).mockResolvedValueOnce({
    ...response, factor: "rsi_20d", unit: "points", overlay: null,
  });
  const client = new QueryClient();
  const view = render(
    <QueryClientProvider client={client}>
      <FactorValuesPanel token="token" owner="owner" configuration="prices" factor="sma_20d" />
    </QueryClientProvider>,
  );
  const table = await screen.findByRole("table", { name: "因子值明细" });
  expect(within(table).getByText("65.75")).toBeTruthy();
  expect(within(table).getByText("缺失或历史不足")).toBeTruthy();
  expect((await screen.findByLabelText("绘制的序列")).textContent).toBe('[["后复权收盘价",[65.75,null]],["SMA20",[60.25,null]]]');
  expect(screen.getByText("same-snapshot")).toBeTruthy();
  view.rerender(
    <QueryClientProvider client={client}>
      <FactorValuesPanel token="token" owner="owner" configuration="prices" factor="rsi_20d" />
    </QueryClientProvider>,
  );
  expect((await screen.findByLabelText("RSI 刻度")).textContent).toBe("0–100");
  expect(screen.queryByRole("columnheader", { name: "后复权收盘价" })).toBeNull();
});

const fixedPage = (day: string, value: number, next: string | null) => ({
  configuration_id: "history", configuration_hash: "freeze-a", dataset_id: "dataset-a",
  snapshot_id: "snapshot-a", feature_versions: ["version-a"], factor: "kdj_k_9_3_3",
  definition_hash: "kdj-k", source_identity: "source-receipt", history_mode: "current_restated",
  policy_hash: "policy", coverage: [{ year: 2026, feature: "kdj_k_9_3_3", expected: 252,
    available: 250, missing: 2, not_known: 0, duplicate: 0, coverage: 250 / 252 }],
  dataset_ready: true, readiness_blockers: [], readiness_warnings: [], unit: "points",
  start: "2026-01-29", end: "2026-02-21", symbols: ["000423.SZ"],
  rows: [{ sample_date: day, entity_id: "000423.SZ", value, feature_status: "available",
    feature_known_at: "2026-01-03T15:59:59Z", dataset_eligible: true, exclusion_reasons: [] }],
  companions: [{ name: "kdj_d_9_3_3", definition_hash: "kdj-d", unit: "points", values: [value + 1] }],
  page: { start: "2026-01-29", end: "2026-02-21", symbols: ["000423.SZ"], next_cursor: next,
    observed_through: "2026-11-23T15:59:59Z", source_retrieved_at: "2026-11-24T15:59:59Z" },
} satisfies OpenApiSchemas["FactorValuesRead"]);

function renderFixedHistory() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <FactorValuesPanel token="test" owner="test" configuration="history" factor="kdj_k_9_3_3" />
    </QueryClientProvider>,
  );
}

it("固定跨月页断线后用原游标恢复，并累积对齐的多线与覆盖", async () => {
  getFactorValues.mockResolvedValueOnce(fixedPage("2026-01-30", 20, "page-2"))
    .mockRejectedValueOnce(new Error("断线"))
    .mockResolvedValueOnce(fixedPage("2026-02-02", 30, null));
  renderFixedHistory();
  await screen.findByText("无法连接量化服务，请检查连接后重试。");
  expect(screen.getByRole("table", { name: "因子值明细" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重新读取" }));
  expect(await screen.findByText("2026-02-02")).toBeTruthy();
  expect((await screen.findByLabelText("绘制的数据")).textContent).toBe("[20,30]");
  expect((await screen.findByLabelText("绘制的序列")).textContent).toBe('[["KDJ · K 值",[20,30]],["KDJ · D 值",[21,31]]]');
  expect(screen.queryByRole("button", { name: "读取下一批观测" })).toBeNull();
  expect(getFactorValues.mock.calls.slice(1).map((call) => call[3].cursor)).toEqual(["page-2", "page-2"]);
});

it("授权撤回后续页不会保留旧图和行", async () => {
  const error = await ApiClientError.fromResponse(new Response(
    JSON.stringify({ detail: "冻结来源已撤权" }), { status: 403 },
  ));
  getFactorValues.mockResolvedValueOnce(fixedPage("2026-01-30", 20, "before-revoke"))
    .mockRejectedValueOnce(error);
  renderFixedHistory();
  await screen.findByText("冻结来源已撤权");
  expect(screen.queryByRole("table", { name: "因子值明细" })).toBeNull();
  expect(screen.queryByLabelText("绘制的数据")).toBeNull();
});


it("首次读取近三个自然月，后台按相邻的左闭右开区间预读一页", async () => {
  const initial = { ...fixedPage("2026-02-17", 15, null), start: "2025-08-01", end: "2026-04-01" };
  getFactorValues.mockResolvedValueOnce(initial)
    .mockResolvedValueOnce(fixedPage("2026-03-15", 32, null))
    .mockResolvedValueOnce(fixedPage("2025-11-17", 15, null));
  renderFixedHistory();
  expect((await screen.findByLabelText("绘制的数据")).textContent).toBe("[32]");
  expect(getFactorValues.mock.calls[1][3]).toMatchObject({ start: "2025-12-31", end: "2026-04-01" });
  await screen.findByText("2025-11-17");
  expect(getFactorValues.mock.calls[2][3]).toMatchObject({ start: "2025-09-30", end: "2025-12-31" });
});
