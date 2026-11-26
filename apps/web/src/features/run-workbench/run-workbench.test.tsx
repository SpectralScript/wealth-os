import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { fetchAutomationNotices, fetchAutomationPlans, type AutomationPlan } from "@/lib/api/automation-plans";
import { fetchHealth } from "@/lib/api/platform";
import { fetchRuns } from "@/lib/api/program-runs";
import type { RunSummary } from "@/types/program-run";

import { RunWorkbench } from "./run-workbench";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ status: "authenticated", accessToken: "sample", user: { id: "alice", roles: ["viewer"] } }),
}));
vi.mock("@/lib/api/automation-plans", () => ({ fetchAutomationNotices: vi.fn(), fetchAutomationPlans: vi.fn() }));
vi.mock("@/lib/api/program-runs", () => ({ fetchRuns: vi.fn() }));
vi.mock("@/lib/api/platform", () => ({ fetchHealth: vi.fn() }));

const now = "2026-11-25T08:00:00+08:00";
const saved = (operation: string, extra: Partial<RunSummary> = {}): RunSummary => ({
  operation, run_id: operation + "-run", status: "SUCCEEDED", phase: "succeeded",
  attempt_number: 1, max_attempts: 1, created_at: now, updated_at: now, finished_at: now,
  execution_ms: 100, queue_ms: 50, retry_not_before: null, persist_result: true, has_result: true,
  retry_of_run_id: null, failure_code: null, can_cancel: false, can_retry: false, lock_version: 2,
  ...extra,
});
const page = (items: RunSummary[] = []) => ({ items, sampled_at: now, next_cursor: null });

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchHealth).mockResolvedValue({
    checked_at: now, components: [], environment: "development", service: "WealthOS",
    status: "OK", status_text: "正常", version: "0.1.0",
  });
  vi.mocked(fetchRuns).mockResolvedValue(page());
  vi.mocked(fetchAutomationPlans).mockResolvedValue({ items: [], next_cursor: null });
});

function open() {
  render(<QueryClientProvider client={new QueryClient()}><RunWorkbench /></QueryClientProvider>);
}

it("只汇总核心运行，结果和异常回链到原记录", async () => {
  vi.mocked(fetchRuns).mockImplementation(async (_token, _status, _before, _signal, operation) => {
    if (operation === "factor.evaluate") return page([saved(operation, {
      factor_evaluation: { factor: "book_to_price", horizon: 1, direction: 1 },
    })]);
    if (operation) return page([saved(operation)]);
    return page([
      saved("data.prepare", { status: "FAILED", phase: "failed" }),
      saved("model.baseline", { status: "FAILED", phase: "failed" }),
    ]);
  });
  vi.mocked(fetchAutomationPlans).mockResolvedValue({
    items: [{ id: "plan-id", enabled: true, spec: { name: "本人计划" } } as AutomationPlan], next_cursor: null,
  });
  vi.mocked(fetchAutomationNotices).mockResolvedValue({ items: [{
    id: "missed:1", reason_code: "deadline_passed", kind: "missed", occurred_at: now,
    scheduled_date: "2026-11-25", occurrence_id: "occurrence", message: "已经错过时窗。",
  }] });
  open();

  expect(await screen.findByText("book_to_price · 1 日")).toBeTruthy();
  expect(screen.getByRole("link", { name: "查看固定因子评估结果" }).getAttribute("href")).toBe(
    "/tasks/runs?runId=factor.evaluate-run&operation=factor.evaluate#run-detail",
  );
  expect((await screen.findByRole("link", { name: "处理计划异常" })).getAttribute("href")).toBe(
    "/quant/strategies?plan=plan-id#automation-plans",
  );
  expect(screen.getAllByRole("link", { name: "查看失败详情" })).toHaveLength(1);
  expect(fetchRuns).toHaveBeenCalledWith("sample", "SUCCEEDED", undefined, expect.any(AbortSignal), "factor.evaluate", true);
  expect(fetchAutomationPlans).toHaveBeenCalledWith("sample", "", expect.any(AbortSignal), { limit: 4, enabled: true });
  expect(await screen.findByText("正常")).toBeTruthy();
});

it("单项读取失败可以重试，其他区域保留真实空态", async () => {
  vi.mocked(fetchHealth).mockRejectedValueOnce(new Error("健康检查暂时不可用"));
  open();
  expect(await screen.findByText("健康检查暂时不可用")).toBeTruthy();
  expect(await screen.findByText("暂无启用的运行计划")).toBeTruthy();
  expect(await screen.findByText("本批暂无可查看的固定因子评估结果")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(await screen.findByText("正常")).toBeTruthy();
});
