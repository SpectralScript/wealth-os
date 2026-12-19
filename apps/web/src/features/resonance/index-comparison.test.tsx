import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import { getJson } from "@/lib/api/core";
import { IndexComparisonChart } from "./index-comparison";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "test", user: { id: "alice" } }),
}));
vi.mock("@/lib/api/core", async (original) => ({
  ...(await original<typeof import("@/lib/api/core")>()), getJson: vi.fn(),
}));
vi.mock("@/features/metrics/metric-series-chart", () => ({
  MetricSeriesChart: ({ plots }: { plots: MetricPlotSeries[] }) =>
    <output data-testid="curves">{JSON.stringify(plots)}</output>,
}));

const start = "2026-12-15", end = "2026-12-17";
const plots = () => JSON.parse(screen.getByTestId("curves").textContent!) as MetricPlotSeries[];

function show(mode: "nav" | "gain" | "off", frozenSse = false) {
  vi.clearAllMocks();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <IndexComparisonChart label="收益" range={{ start, end }} mode={mode} frozenSse={frozenSse}
        plots={[{ id: "run", name: "策略", chart: "line", unit: "number",
          points: [[start, 1], ["2026-12-16", 1], [end, 1]] }]} />
    </QueryClientProvider>,
  );
}

function response(path: string) {
  const symbol = path.split("?")[0].split("/").at(-1);
  const late = symbol === "000688.SH";
  return { symbol, status: "ok", used_previous_close: !late,
    values: late ? { [end]: 1 } : { [start]: 1, [end]: 0.75 } };
}

it("五个指数按账本交易日展示收益，保留零值、负值和缺口", async () => {
  vi.mocked(getJson).mockImplementation(async (path) => response(path));
  show("gain");
  await waitFor(() => expect(plots()).toHaveLength(6));
  expect(plots().map((p) => p.name)).toEqual(["策略", "上证指数", "沪深300", "中证1000", "科创50", "创业板指"]);
  expect(plots()[1].points).toEqual([[start, 0], ["2026-12-16", null], [end, -0.25]]);
  expect(plots()[4].points).toEqual([[start, null], ["2026-12-16", null], [end, 0]]);
  expect(screen.getByText(/科创50从 2026-12-17 收盘起算/)).toBeTruthy();
});

it("原有上证基准不重复请求，单个指数失败可独立重试", async () => {
  vi.mocked(getJson).mockRejectedValueOnce(new Error("暂不可用"))
    .mockImplementation(async (path) => response(path));
  show("nav", true);
  const retry = await screen.findByRole("button", { name: "重试指数行情" });
  await waitFor(() => expect(plots()).toHaveLength(4));
  fireEvent.click(retry);
  await waitFor(() => expect(plots()).toHaveLength(5));
  expect(plots()[1].points.at(-1)).toEqual([end, 0.75]);
  expect(getJson).toHaveBeenCalledTimes(5);
  expect(vi.mocked(getJson).mock.calls.some(([path]) => path.includes("000001.SH"))).toBe(false);
});

it("回撤与金额视图不请求价格指数", () => {
  show("off");
  expect(getJson).not.toHaveBeenCalled();
  expect(plots()).toHaveLength(1);
});
