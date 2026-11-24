import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import * as api from "@/lib/api/strategy-applications";
import type { StrategyVersion } from "@/lib/api/strategy-versions";

import { StrategyExecutionPanel } from "./strategy-execution-panel";

vi.mock("@/lib/api/strategy-applications", () => ({
  fetchStrategyDatasets: vi.fn(),
  preflightStrategy: vi.fn(),
  saveStrategyApplication: vi.fn(),
}));

const hash = "sha256:" + "a".repeat(64);
const version: StrategyVersion = {
  artifact_id: hash, id: "version-1", revision: 1, enabled: true, available: true,
  receipt: {
    package: {
      schema_version: "wealth-os.strategy-package/v1", name: "hold_demo", title: "持有示例",
      version: "1.0.0", entry: "decide", dataset_names: ["market"], source_hash: hash,
      parameter_defaults: { lookback_sessions: 20 },
    },
    reference: {
      schema_version: "wealth-quant.strategy-ref/v1", name: "hold_demo", version: "1.0.0",
      identity_hash: hash, reference_hash: hash, implementation_hash: hash,
      configuration_hash: hash, package_hash: null,
    },
    source_identity: hash,
  },
};

function mount() {
  render(<QueryClientProvider client={new QueryClient()}>
    <StrategyExecutionPanel token="token" owner="owner" version={version} onClose={vi.fn()} />
  </QueryClientProvider>);
}

beforeEach(() => vi.resetAllMocks());

it("没有固定 Dataset 时提供输入准备入口", async () => {
  vi.mocked(api.fetchStrategyDatasets).mockResolvedValue({ items: [], next_cursor: null });
  mount();
  expect(await screen.findByText("暂无已保存的 Dataset")).toBeTruthy();
  expect(screen.getByRole("link", { name: "前往准备输入" }).getAttribute("href"))
    .toBe("/data/assets?item=cn_a_daily_bars&feature=inputs");
  expect(screen.queryByRole("button", { name: "预检执行输入" })).toBeNull();
});

it("必须填齐具名槽位才能预检和提交", async () => {
  vi.mocked(api.fetchStrategyDatasets).mockResolvedValue({
    items: [{ id: "fixed-input", name: "市场数据", dataset_id: hash }],
    next_cursor: null,
  });
  mount();
  fireEvent.click(await screen.findByRole("button", { name: "预检执行输入" }));
  expect(await screen.findByText("请选择 Dataset 槽位 market 的固定数据。")).toBeTruthy();
  expect(api.preflightStrategy).not.toHaveBeenCalled();
  expect(screen.queryByRole("button", { name: "提交固定申请" })).toBeNull();
});
