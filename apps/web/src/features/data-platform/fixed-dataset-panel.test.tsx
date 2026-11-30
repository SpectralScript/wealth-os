import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { DataPlatformClient } from "@/lib/api/data-platform";
import type { InputConfigurationRead } from "@/types/data-platform";
import { FixedDatasetPanel } from "./fixed-dataset-panel";

const result = {
  id: "config-1", name: "fixed-input", configuration_hash: "sha256:frozen", created_at: "2026-10-24T08:00:00Z",
  snapshot: { input_bindings: [], missing_inputs: [] }, dataset: null, dataset_id: null,
  dataset_run_id: null, dataset_status: "ready_to_build", blockers: [], reused: false,
} as unknown as InputConfigurationRead;

function view(value = result, canBuild = true, runStatus = "QUEUED") {
  const materialize = vi.fn().mockResolvedValue({ run_id: "new-run", reused: false, status: "QUEUED" });
  const getRun = vi.fn().mockImplementation((id: string) => id === "old-run" ? Promise.resolve({ run: { status: runStatus } }) : new Promise(() => {}));
  const client = { materializeInputConfiguration: materialize, getInputDatasetRun: getRun } as unknown as DataPlatformClient;
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  render(<QueryClientProvider client={queries}><FixedDatasetPanel result={value} canBuild={canBuild} client={client} cacheScope="alice:admin" /></QueryClientProvider>);
  return { materialize, getRun, queries };
}

describe("锁定数据集的创建与恢复", () => {
  it("只在显式点击后登记作业并显示运行入口和等待状态", async () => {
    const { materialize } = view();
    expect(materialize).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "创建并保存数据集" }));
    expect((await screen.findByRole("link", { name: "查看数据集创建记录" })).getAttribute("href")).toBe("/tasks/runs?runId=new-run#run-detail");
    expect(materialize).toHaveBeenCalledWith("config-1", expect.any(String));
    expect(screen.getByText("后台正在创建并保存数据集")).toBeTruthy();
    expect(screen.queryByText("数据集已保存")).toBeNull();
  });

  it("页面恢复失败运行后保留终态链接并允许明确新提交", async () => {
    const { materialize, getRun } = view({ ...result, dataset_run_id: "old-run" }, true, "FAILED");
    expect(await screen.findByText("未能创建数据集")).toBeTruthy();
    expect(screen.getByRole("link", { name: "查看数据集创建记录" }).getAttribute("href")).toBe("/tasks/runs?runId=old-run#run-detail");
    fireEvent.click(screen.getByRole("button", { name: "创建并保存数据集" }));
    await waitFor(() => expect(materialize).toHaveBeenCalledOnce());
    expect(getRun).toHaveBeenCalledWith("old-run", expect.any(AbortSignal));
    expect(screen.getByRole("link", { name: "查看数据集创建记录" }).getAttribute("href")).toBe("/tasks/runs?runId=new-run#run-detail");
  });

  it("只读角色没有构建入口", () => {
    const { materialize } = view(result, false);
    expect(screen.queryByRole("button", { name: "创建并保存数据集" })).toBeNull();
    expect(screen.getByText(/当前账号可查看自己的输入配置/)).toBeTruthy();
    expect(materialize).not.toHaveBeenCalled();
  });

  it("保存成功展示固定编号与缺失值而不宣称质量合格", () => {
    const saved = { ...result, dataset_status: "saved", dataset_id: "sha256:dataset-a",
      dataset: { start: "2026-09-21", end: "2026-09-24", symbols: ["000001.SZ"], history_mode: "current_restated", rows: [{ sample_date: "2026-09-21", feature: null }] },
    } as unknown as InputConfigurationRead;
    view(saved);
    expect(screen.getByText("数据集：sha256:dataset-a")).toBeTruthy();
    expect(screen.getByText(/运行前会检查数据是否齐全、标签是否完整/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "前往因子目录" }).getAttribute("href")).toBe("/quant/factors");
    fireEvent.click(screen.getByText("查看固定样本预览（1 行）"));
    expect(screen.getByText("缺失")).toBeTruthy();
  });
});
