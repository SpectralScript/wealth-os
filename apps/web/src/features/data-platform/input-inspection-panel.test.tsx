import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { InputInspectionPanel } from "./input-inspection-panel";
import { DataPlatformApiError, type DataPlatformClient } from "@/lib/api/data-platform";
import type { InputInspectionRead } from "@/types/data-platform";

const inspect = vi.fn(), prepare = vi.fn(), freeze = vi.fn(), select = vi.fn();
const report: InputInspectionRead = {
  configuration_id: "config-1", configuration_hash: "sha256:config", execution_status: "blocked",
  readiness: { status: "not_evaluated", ready: null, coverage: null, missing: null, reason: "固定 Dataset 尚未生成，不能评估质量。" },
  blockers: [{ code: "INPUT-G01", owner: "WealthQuant", message: "公共桥接缺失" }],
  source: { version_id: "sha256:standard", history_mode: "current_restated", verified_rows: 6, verification_query_hash: "sha256:query", source_identity: "sha256:source",
    versions: [{ version_id: "sha256:standard", data_name: "daily_prices", kind: "standard", declared_history_mode: "current_restated", recipe_hash: "sha256:recipe", upstream_versions: ["sha256:raw"], source_snapshot_ids: ["sha256:snapshot"] }],
    sources: [{ snapshot_id: "sha256:snapshot", source_name: "tushare", data_name: "daily_prices", raw_version_id: "sha256:raw", retrieved_at: "2026-10-20T08:00:00Z", row_count: 6 }] },
  integrity_scope: "root_partitions_and_lineage_metadata", history_notice: "当前重述不能用作完整历史或时点输入。",
  dependencies: [{ kind: "universes", definition: "explicit", asset: "trading_calendar", status: "not_bound" }],
  impact: { scope: "own_configurations_for_this_reference", configurations: [{ id: "config-1", name: "原输入", configuration_hash: "sha256:config" }, { id: "config-2", name: "另一个输入", configuration_hash: "sha256:other" }], total_configurations: 2, next_cursor: null,
    producer_run: { run_id: "run-1", status: "SUCCEEDED" }, downstream_status: "not_admitted", reason: "尚未准入固定 Dataset 下游执行，不提供全局影响结论。" },
  recovery: { can_prepare: true, can_freeze: true, preserves_old_references: true, notice: "准备新版本、冻结新配置，旧结果保持原身份。" },
};
function view(scope = "alice:admin") {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><InputInspectionPanel client={{ inspectInputConfiguration: inspect } as unknown as DataPlatformClient} configurationId="config-1" cacheScope={scope} onPrepare={prepare} onFreeze={freeze} onSelect={select} /></QueryClientProvider>);
}
beforeEach(() => { vi.clearAllMocks(); inspect.mockResolvedValue(report); });

describe("就绪、质量与血缘检查", () => {
  it("加载阶段不显示缓存质量结论", async () => {
    inspect.mockReturnValue(new Promise(() => {})); view();
    expect(await screen.findByText("正在重新授权并核对固定内容与来源链")).toBeTruthy();
    expect(screen.queryByText("固定内容已回读，质量门禁仍保留")).toBeNull();
  });
  it("未知覆盖和缺失不显示为零或就绪，并保留当前重述限制", async () => {
    view(); expect(await screen.findByText("质量未评估")).toBeTruthy();
    expect(screen.getAllByText("未评估")).toHaveLength(3);
    expect(screen.getByText("当前重述不能用作完整历史或时点输入。")).toBeTruthy();
    expect(screen.getByText(/公共查询已校验根版本的 6 条物理记录/)).toBeTruthy();
    expect(screen.queryByText("0%")).toBeNull();
    expect(inspect).toHaveBeenCalledWith("config-1", null, expect.any(AbortSignal), null);
  });
  it("显示公共身份和来源边而不将其变成未授权读取链接", async () => {
    view(); expect(await screen.findByText("固定来源血缘")).toBeTruthy();
    expect(screen.getByText("sha256:standard")).toBeTruthy();
    expect(screen.getByText("tushare · 来源采集记录")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "sha256:raw" })).toBeNull();
    expect(screen.getByText("未绑定精确版本")).toBeTruthy();
  });
  it("恢复入口与本人来源运行指向真实操作", async () => {
    view(); fireEvent.click(await screen.findByRole("button", { name: "准备新来源版本" }));
    fireEvent.click(screen.getByRole("button", { name: "另冻新输入配置" }));
    expect(prepare).toHaveBeenCalledOnce(); expect(freeze).toHaveBeenCalledOnce();
    expect(screen.getByRole("link", { name: "查看本人来源准备运行" }).getAttribute("href")).toBe("/tasks/runs?runId=run-1#run-detail");
    fireEvent.click(screen.getByRole("button", { name: "另一个输入" })); expect(select).toHaveBeenCalledWith("config-2");
    expect((screen.getByRole("button", { name: "原输入" }) as HTMLButtonElement).disabled).toBe(true);
  });
  it("固定归档不可用时隐藏旧结果，管理员修复后可重新检查", async () => {
    const unavailable = new DataPlatformApiError({
      code: "fixed_data_invalid",
      message: "上游版本已损坏",
      retryable: false,
      status: 409,
    });
    inspect.mockResolvedValueOnce(report).mockRejectedValueOnce(unavailable).mockResolvedValue(report);
    view(); fireEvent.click(await screen.findByRole("button", { name: "重新检查输入" }));
    expect(await screen.findByText("上游版本已损坏")).toBeTruthy();
    expect(screen.queryByText("固定内容已回读，质量门禁仍保留")).toBeNull();
    expect(screen.queryByRole("button", { name: "准备新来源版本" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "恢复后重新检查" }));
    expect(await screen.findByText("固定内容已回读，质量门禁仍保留")).toBeTruthy();
    await waitFor(() => expect(inspect).toHaveBeenCalledTimes(3));
  });
  it("本人影响索引分页重新授权，不能显示其他页的缓存行", async () => {
    inspect.mockResolvedValueOnce({ ...report, impact: { ...report.impact, next_cursor: "config-2" } }).mockResolvedValue({ ...report, impact: { ...report.impact, configurations: [{ id: "config-3", name: "下一页输入", configuration_hash: "sha256:third" }] } });
    view(); fireEvent.click(await screen.findByRole("button", { name: "下一组影响配置" }));
    expect(await screen.findByRole("button", { name: "下一页输入" })).toBeTruthy();
    expect(inspect).toHaveBeenLastCalledWith("config-1", "config-2", expect.any(AbortSignal), null);
    expect(screen.queryByRole("button", { name: "另一个输入" })).toBeNull();
  });
  it("只读角色没有提交恢复入口或他人的准备运行链接", async () => {
    inspect.mockResolvedValue({ ...report, recovery: { ...report.recovery, can_prepare: false, can_freeze: false }, impact: { ...report.impact, producer_run: null } });
    view("bob:viewer"); expect(await screen.findByText("质量未评估")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "准备新来源版本" })).toBeNull();
    expect(screen.queryByRole("button", { name: "另冻新输入配置" })).toBeNull();
    expect(screen.queryByRole("link", { name: "查看本人来源准备运行" })).toBeNull();
    expect(screen.getByText("没有可展示的本人来源准备运行；共享来源不会共享运行详情。")).toBeTruthy();
  });
});

const qualityReport: InputInspectionRead = {
  ...report, execution_status: "ready",
  readiness: { status: "evaluated", ready: true, coverage: null, missing: null, reason: "只覆盖冻结股票池和特征。", policy_hash: "sha256:policy",
    checks: [{ year: 2026, feature: "book_to_price", expected: 3, available: 3, missing: 0, not_known: 0, duplicate: 0, coverage: 1 }],
    warnings: ["当前重述来源，不能提升为历史 PIT。"], blockers: [], exclusion_counts: {} },
  dataset: { dataset_id: "sha256:dataset", snapshot_id: "sha256:manifest", source_identity: "sha256:source", policy: { policy: { minimum_coverage: .95, minimum_eligible_samples_per_year: 1, require_complete_history: false } },
    history_mode: "current_restated", start: "2026-09-21", end: "2026-09-24", symbols: ["000001.SZ"], features: ["book_to_price"], labels: ["forward_adjusted_return_1d"], readiness: report.readiness,
    components: [{ component: "features.book_to_price", version_ids: ["sha256:feature"], rows: 3 }], label_samples: [{ label: "forward_adjusted_return_1d", label_status: "not_matured" }], versions: report.source.versions, sources: report.source.sources },
  impact: { ...report.impact, scope: "own_configurations_and_runs_for_reference_or_dataset", downstream_status: "recorded", total_runs: 2, runs_next_cursor: "run-build",
    runs: [{ run_id: "run-build", configuration_id: "config-1", configuration_hash: "sha256:config", operation: "dataset.create", status: "SUCCEEDED", dataset_id: "sha256:dataset", policy_hash: "sha256:policy" }] },
  recovery: { ...report.recovery, can_check: true },
};

it("逐项质量原值、冻结策略、历史警告和标签边界分别展示", async () => {
  inspect.mockResolvedValue(qualityReport); view();
  expect(await screen.findByText("固定输入门禁已通过")).toBeTruthy();
  expect(screen.getByText("95%")).toBeTruthy();
  expect(screen.getByText("100.00%")).toBeTruthy();
  expect(screen.getByText("2026 · book_to_price")).toBeTruthy();
  expect(screen.getByText("当前重述来源，不能提升为历史 PIT。")).toBeTruthy();
  expect(screen.getByText(/标签只展示公共原值和状态，不参与当前就绪门禁/)).toBeTruthy();
  expect(screen.getByText("not_matured")).toBeTruthy();
  expect(screen.getByRole("button", { name: "验证固定输入" })).toBeTruthy();
  expect(screen.getByRole("link", { name: /Dataset 构建 · run-buil/ }).getAttribute("href")).toContain("run-build");
});

it("质量阻断与尚不可知不能以可验证或就绪展示", async () => {
  inspect.mockResolvedValue({ ...qualityReport, execution_status: "blocked", readiness: { ...qualityReport.readiness, ready: false, blockers: ["存在未来样本，禁止执行"], checks: [{ ...qualityReport.readiness.checks![0], available: 2, not_known: 1, coverage: 2 / 3 }] }, recovery: { ...qualityReport.recovery, can_check: false } });
  view(); expect(await screen.findByText("公共质量阻断")).toBeTruthy();
  expect(screen.getByText("存在未来样本，禁止执行")).toBeTruthy();
  expect(screen.getByText("66.67%")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "验证固定输入" })).toBeNull();
  expect(screen.queryByText("固定输入门禁已通过")).toBeNull();
});

it("验证使用平台任务并链接真实回执，消费运行独立分页", async () => {
  const check = vi.fn().mockResolvedValue({ run_id: "run-check", reused: false, status: "QUEUED" });
  const getRun = vi.fn().mockResolvedValue({ run: { status: "SUCCEEDED" } });
  inspect.mockResolvedValue(qualityReport);
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><InputInspectionPanel client={{ inspectInputConfiguration: inspect, checkInputReadiness: check, getInputDatasetRun: getRun } as unknown as DataPlatformClient} configurationId="config-1" cacheScope="alice:admin" onPrepare={prepare} onFreeze={freeze} onSelect={select} /></QueryClientProvider>);
  fireEvent.click(await screen.findByRole("button", { name: "验证固定输入" }));
  expect(await screen.findByRole("link", { name: /查看输入验证运行 · 已成功/ })).toBeTruthy();
  expect(check).toHaveBeenCalledWith("config-1", expect.any(String));
  inspect.mockResolvedValue({ ...qualityReport, impact: { ...qualityReport.impact, runs_next_cursor: null, runs: [{ ...qualityReport.impact.runs![0], run_id: "run-check", operation: "dataset.check" }] } });
  fireEvent.click(screen.getByRole("button", { name: "下一组消费运行" }));
  expect(await screen.findByRole("link", { name: /输入就绪验证 · run-chec/ })).toBeTruthy();
  expect(inspect).toHaveBeenLastCalledWith("config-1", null, expect.any(AbortSignal), "run-build");
  expect(screen.queryByRole("link", { name: /Dataset 构建 · run-buil/ })).toBeNull();
});

it("就绪输入的只读检查不提供验证任务按钮", async () => {
  inspect.mockResolvedValue({ ...qualityReport, recovery: { ...qualityReport.recovery, can_check: false, can_prepare: false, can_freeze: false } });
  view("alice:viewer"); expect(await screen.findByText("固定输入门禁已通过")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "验证固定输入" })).toBeNull();
});
