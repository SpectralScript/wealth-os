import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { fetchAutomationNotices, fetchAutomationPlans, type AutomationPlan } from "@/lib/api/automation-plans";
import { fetchTaskRuns } from "@/lib/api/program-runs";
import type { RunSummary } from "@/types/program-run";

import { RunTasksWorkspace } from "./run-tasks-workspace";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ status: "authenticated", accessToken: "sample", user: { id: "alice", roles: ["viewer"] } }),
}));
vi.mock("@/lib/api/automation-plans", () => ({ fetchAutomationNotices: vi.fn(), fetchAutomationPlans: vi.fn() }));
vi.mock("@/lib/api/program-runs", () => ({ fetchTaskRuns: vi.fn() }));

const now = "2026-11-25T08:00:00+08:00";
const run: RunSummary = {
  operation: "risk.calculate", run_id: "failure-id", status: "FAILED", phase: "failed",
  attempt_number: 2, max_attempts: 2, created_at: now, updated_at: now, finished_at: now,
  execution_ms: 100, queue_ms: 50, retry_not_before: null, persist_result: false, has_result: false,
  retry_of_run_id: null, failure_code: "execution_timeout", can_cancel: false, can_retry: true, lock_version: 4,
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(fetchTaskRuns).mockResolvedValue({ items: [], sampled_at: now, next_cursor: null });
});

function open(workspace: "attention" | "search") {
  render(<QueryClientProvider client={new QueryClient()}>
    <RunTasksWorkspace workspace={workspace} />
  </QueryClientProvider>);
}

it("待办回到原失败和启用计划的通知入口", async () => {
  vi.mocked(fetchTaskRuns).mockResolvedValue({ items: [run], sampled_at: now, next_cursor: null });
  vi.mocked(fetchAutomationPlans).mockResolvedValue({
    items: [{ id: "plan-id", enabled: true, spec: { name: "本人计划" } } as AutomationPlan], next_cursor: null,
  });
  vi.mocked(fetchAutomationNotices).mockResolvedValue({ items: [{
    id: "missed:1", reason_code: "deadline_passed", kind: "missed", occurred_at: now,
    scheduled_date: "2026-11-25", occurrence_id: "occurrence", message: "已经错过时窗。",
  }] });
  open("attention");

  expect((await screen.findByRole("link", { name: "查看失败详情" })).getAttribute("href")).toBe(
    "/tasks/runs?runId=failure-id#run-detail",
  );
  expect((await screen.findByRole("link", { name: "查看此计划的通知" })).getAttribute("href")).toBe(
    "/quant/strategies?plan=plan-id#automation-plans",
  );
  expect(fetchAutomationPlans).toHaveBeenCalledWith("sample", "", expect.any(AbortSignal), { limit: 4, enabled: true });
  expect(fetchTaskRuns).toHaveBeenCalledWith("sample", expect.objectContaining({ scope: "attention" }), expect.any(AbortSignal));
});

it("提交检索后按新条件读取并可重试暂时错误", async () => {
  open("search");
  expect(await screen.findByText("暂无匹配的运行")).toBeTruthy();

  vi.mocked(fetchTaskRuns).mockRejectedValueOnce(new Error("检索暂时不可用"));
  const search = screen.getByRole("searchbox", {
    name: "搜索关键词",
    description: "可输入运行编号、操作代码、因子代码或策略名称。",
  });
  fireEvent.change(search, { target: { value: "  failure  " } });
  fireEvent.click(screen.getByRole("button", { name: "检索" }));
  expect(await screen.findByText("检索暂时不可用")).toBeTruthy();
  vi.mocked(fetchTaskRuns).mockResolvedValue({ items: [run], sampled_at: now, next_cursor: null });
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(await screen.findByRole("link", { name: "查看失败详情" })).toBeTruthy();
  expect(fetchTaskRuns).toHaveBeenLastCalledWith(
    "sample", expect.objectContaining({ scope: "search", term: "failure", before: "" }), expect.any(AbortSignal),
  );
});
