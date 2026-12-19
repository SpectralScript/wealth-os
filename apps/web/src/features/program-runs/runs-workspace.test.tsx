import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiClientError } from "@/lib/api/core";
import * as api from "@/lib/api/program-runs";
import type {
  RunDetail,
  RunEnvironment,
  RunSummary,
} from "@/types/program-run";

import { RunsWorkspace } from "./runs-workspace";

const routing = vi.hoisted(() => ({
  search: "",
  push: vi.fn(),
  authenticated: true,
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: routing.push }),
  useSearchParams: () => new URLSearchParams(routing.search),
}));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    accessToken: routing.authenticated ? "token" : null,
    user: routing.authenticated ? { id: "alice" } : null,
  }),
}));
vi.mock("@/components/ui/notification", () => ({
  useNotifications: () => ({ notify: vi.fn() }),
}));
vi.mock("@/lib/api/program-runs", () => ({
  fetchRunEnvironments: vi.fn(),
  fetchRuns: vi.fn(),
  fetchRunDetail: vi.fn(),
  fetchRunEvents: vi.fn(),
  submitRun: vi.fn(),
  cancelRun: vi.fn(),
  retryRun: vi.fn(),
  readRunResult: vi.fn(),
  restoreRunResult: vi.fn(),
}));
const id = "11111111-1111-4111-8111-111111111111";
const at = "2026-10-24T10:00:00+08:00";
const environment: RunEnvironment = {
  profile_id: "sha256:" + "a".repeat(64),
  execution_environment_id: "sha256:" + "b".repeat(64),
  wealth_quant_version: "0.2.0",
  python: "3.12.11",
  platform: "linux-aarch64",
  dependency_mode: "source",
  source_commit: "d".repeat(40),
  source_tree_sha256: "c".repeat(64),
  dependency_lock_sha256: "e".repeat(64),
  wheel_sha256: null,
  dispatch_enabled: true,
  execution_enabled: true,
  result_storage_available: true,
};
const summary: RunSummary = {
  run_id: id,
  operation: "risk.calculate",
  status: "SUCCEEDED",
  phase: "succeeded",
  attempt_number: 1,
  max_attempts: 2,
  created_at: at,
  updated_at: at,
  finished_at: at,
  queue_ms: 1000,
  execution_ms: 3000,
  retry_not_before: null,
  persist_result: true,
  has_result: true,
  retry_of_run_id: null,
  failure_code: null,
  can_cancel: false,
  can_retry: false,
  lock_version: 4,
};
function detail(overrides: Partial<RunSummary> = {}): RunDetail {
  return {
    summary: { ...summary, ...overrides },
    sampled_at: at,
    environment,
    input_snapshot: { weights: { A: 0.6, B: 0.4 } },
    fingerprint: "f".repeat(64),
    configuration_hash: "a".repeat(64),
    environment_hash: "b".repeat(64),
    recovery_attempts: 0,
    projection_version: 1,
    attempts: [
      {
        number: 1,
        status: "SUCCEEDED",
        queued_at: at,
        started_at: at,
        finished_at: at,
        retry_not_before: null,
        failure_code: null,
      },
    ],
    result_projection: {
      daily_variance: 0.000336,
      annualized_volatility: 0.2909845357,
    },
    result_reference: {
      artifact_hash: "sha256:original",
      manifest_hash: "sha256:manifest",
    },
  };
}
function mount() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <RunsWorkspace />
    </QueryClientProvider>,
  );
}
beforeAll(async () => {
  await import("./run-detail");
});

beforeEach(() => {
  vi.resetAllMocks();
  routing.search = "";
  routing.authenticated = true;
  vi.mocked(api.fetchRunEnvironments).mockResolvedValue([environment]);
  vi.mocked(api.fetchRuns).mockResolvedValue({
    items: [summary],
    next_cursor: null,
    sampled_at: at,
  });
  vi.mocked(api.fetchRunDetail).mockResolvedValue(detail());
  vi.mocked(api.fetchRunEvents).mockResolvedValue({
    items: [],
    next_cursor: null,
  });
});

describe("基本运行控制台", () => {
  it("空态给出真实提交入口，未启用执行时禁用创建", async () => {
    vi.mocked(api.fetchRuns).mockResolvedValue({
      items: [],
      next_cursor: null,
      sampled_at: at,
    });
    vi.mocked(api.fetchRunEnvironments).mockResolvedValue([
      { ...environment, execution_enabled: false },
    ]);
    mount();
    expect(await screen.findByText("执行服务尚未启用")).toBeTruthy();
    expect(await screen.findByText("当前没有匹配的运行")).toBeTruthy();
    expect(
      (
        screen.getByRole("button", {
          name: "发起风险计算",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
  });
  it("提交前校验 JSON，网络错误后复用同一幂等键", async () => {
    vi.mocked(api.submitRun).mockRejectedValue(new Error("测试网络暂不可用"));
    mount();
    await waitFor(() =>
      expect(
        (
          screen.getByRole("button", {
            name: "发起风险计算",
          }) as HTMLButtonElement
        ).disabled,
      ).toBe(false),
    );
    fireEvent.click(screen.getByRole("button", { name: "发起风险计算" }));
    fireEvent.change(screen.getByLabelText("资产权重"), {
      target: { value: "{" },
    });
    fireEvent.click(screen.getByRole("button", { name: "提交运行" }));
    expect(await screen.findByText(/JSON 格式有误/)).toBeTruthy();
    expect(api.submitRun).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("资产权重"), {
      target: { value: '{"A":0.6,"B":0.4}' },
    });
    fireEvent.click(screen.getByRole("button", { name: "提交运行" }));
    await screen.findByText("测试网络暂不可用");
    fireEvent.click(screen.getByRole("button", { name: "提交运行" }));
    await waitFor(() => expect(api.submitRun).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.submitRun).mock.calls[0][2]).toBe(
      vi.mocked(api.submitRun).mock.calls[1][2],
    );
  });
  it("按 Escape 关闭风险计算表单后焦点回到发起按钮", async () => {
    mount();
    const trigger = screen.getByRole<HTMLButtonElement>("button", { name: "发起风险计算" });
    await waitFor(() => expect(trigger.disabled).toBe(false));
    trigger.focus();
    fireEvent.click(trigger);
    const weights = await screen.findByLabelText("资产权重");
    weights.focus();
    fireEvent.keyDown(weights, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });
  it("详情独立展示并保留返回列表的筛选和分页位置", async () => {
    routing.search = "?status=SUCCEEDED&before=older&runId=" + id + "&backtestRow=2";
    mount();
    expect(await screen.findByText("sha256:original")).toBeTruthy();
    expect(api.fetchRuns).not.toHaveBeenCalled();
    expect(screen.queryByText("我的运行")).toBeNull();
    expect(screen.getByRole("link", { name: "返回运行列表" }).getAttribute("href"))
      .toBe("/tasks/runs?status=SUCCEEDED&before=older");
    const evidence = screen.getByText("核对冻结输入、源码与执行环境");
    expect(evidence.closest("details")?.open).toBe(false);
    fireEvent.click(evidence);
    expect(evidence.closest("details")?.open).toBe(true);
  });

  it("深链展示原引用、真实时间与尝试，不伪造进度", async () => {
    routing.search = "?runId=" + id;
    mount();
    expect(await screen.findByText("sha256:original")).toBeTruthy();
    expect(screen.getByText("3 秒")).toBeTruthy();
    expect(screen.getByText("源码提交")).toBeTruthy();
    expect(screen.getByText(environment.source_commit!)).toBeTruthy();
    expect(screen.queryByText("wheel 摘要")).toBeNull();
    expect(screen.queryByRole("progressbar")).toBeNull();
    expect(screen.queryByText(/token_hash|locator|code_sha256/)).toBeNull();
    expect(screen.getByRole("button", { name: "读取原始结果" })).toBeTruthy();
  });
  it("等待重试保留活动状态，取消只承诺记录请求", async () => {
    routing.search = "?runId=" + id;
    vi.mocked(api.fetchRunDetail).mockResolvedValue(
      detail({
        phase: "retry_wait",
        status: "RUNNING",
        attempt_number: 2,
        retry_not_before: at,
        can_cancel: true,
        has_result: false,
      }),
    );
    vi.mocked(api.cancelRun).mockImplementation(async () => {
      vi.mocked(api.fetchRunDetail).mockResolvedValue(
        detail({ phase: "cancelling", status: "RUNNING", can_cancel: false }),
      );
      return { run: { status: "RUNNING" } } as Awaited<
        ReturnType<typeof api.cancelRun>
      >;
    });
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "取消运行" }));
    expect(await screen.findByText("等待确认退出")).toBeTruthy();
    expect(api.cancelRun).toHaveBeenCalledWith(
      "token",
      id,
      4,
      expect.any(String),
    );
  });
  it("失败或取消的新建重试使用版本与幂等键并导航到新运行", async () => {
    routing.search = "?runId=" + id;
    vi.mocked(api.fetchRunDetail).mockResolvedValue(
      detail({ status: "CANCELLED", phase: "cancelled", can_retry: true }),
    );
    vi.mocked(api.retryRun).mockResolvedValue({
      run: { run_id: "child" },
    } as Awaited<ReturnType<typeof api.retryRun>>);
    mount();
    fireEvent.click(
      await screen.findByRole("button", { name: "按原输入新建重试" }),
    );
    await waitFor(() =>
      expect(routing.push).toHaveBeenCalledWith(
        expect.stringContaining("runId=child"),
      ),
    );
    expect(api.retryRun).toHaveBeenCalledWith(
      "token",
      id,
      4,
      expect.any(String),
    );
  });
  it("原始引用失效时显示错误，仍明确展示投影来源", async () => {
    routing.search = "?runId=" + id;
    vi.mocked(api.readRunResult).mockRejectedValue(
      new Error("结果未通过完整性校验"),
    );
    mount();
    fireEvent.click(
      await screen.findByRole("button", { name: "读取原始结果" }),
    );
    expect(await screen.findByText("结果未通过完整性校验")).toBeTruthy();
    expect(screen.getByText("以下是本次运行保存的结果摘要。")).toBeTruthy();
    expect(screen.queryByText("原始结果的内容与引用已验证一致。")).toBeNull();
  });
  it("越权深链不会展示上一运行的输入或结果", async () => {
    routing.search = "?runId=other";
    vi.mocked(api.fetchRunDetail).mockRejectedValue(
      new ApiClientError(
        {
          category: "not_found",
          code: "resource_not_found",
          diagnostics: {},
          message: "未找到该运行。",
          request_id: null,
          retryable: false,
          suggestion: "请返回本人列表。",
          title: "运行不可读",
        },
        404,
      ),
    );
    mount();
    expect(await screen.findByText("未找到该运行。")).toBeTruthy();
    expect(screen.queryByText("冻结输入")).toBeNull();
    expect(api.fetchRunEvents).not.toHaveBeenCalled();
  });
  it("成功修复结果摘要后保留原运行深链", async () => {
    routing.search = "?runId=" + id;
    vi.mocked(api.restoreRunResult).mockResolvedValue({
      run: { run_id: id },
    } as Awaited<ReturnType<typeof api.restoreRunResult>>);
    mount();
    fireEvent.click(
      await screen.findByRole("button", { name: "校验并修复结果摘要" }),
    );
    await waitFor(() =>
      expect(api.restoreRunResult).toHaveBeenCalledWith("token", id, 4),
    );
    expect(routing.push).not.toHaveBeenCalled();
  });
});
