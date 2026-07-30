import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DataAutomationsWorkspace } from "@/features/data-platform/data-automations-workspace";
import { DataRunDetailWorkspace } from "@/features/data-platform/data-run-detail-workspace";
import { DataRunsWorkspace } from "@/features/data-platform/data-runs-workspace";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type { AutomationPolicyRead, DataRunDetailRead } from "@/types/data-platform";

const notify = vi.fn();

vi.mock("next/navigation", () => ({
  usePathname: () => "/data/runs",
  useSearchParams: () => new URLSearchParams(),
}));

vi.mock("@/components/ui/notification", () => ({
  useNotifications: () => ({ notify }),
}));

vi.mock("@/features/data-platform/use-data-platform-client", () => ({
  useDataPlatformClient: vi.fn(),
}));

const mockedUseDataPlatformClient = vi.mocked(useDataPlatformClient);

beforeEach(() => notify.mockReset());

describe("DM-34 自动化与运行", () => {
  it("把触发、范围选择和执行目标作为三个独立维度展示", async () => {
    useClient({
      createAutomation: vi.fn(),
      listAutomations: vi.fn().mockResolvedValue({
        items: [automation],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataAutomationsWorkspace />);

    expect(await screen.findByText("market_calendar")).toBeTruthy();
    expect(screen.getAllByText("range").length).toBeGreaterThan(0);
    expect(screen.getAllByText("end_to_end").length).toBeGreaterThan(0);
    expect(screen.getByLabelText("触发方式")).toBeTruthy();
    expect(screen.getByLabelText("范围选择模式")).toBeTruthy();
    expect(screen.getByLabelText("执行目标")).toBeTruthy();
  });

  it("Run 目录只显示后端正式状态和三个正交运行事实", async () => {
    useClient({
      listRuns: vi.fn().mockResolvedValue({
        items: [runDetail.run],
        next_cursor: null,
        total: 1,
      }),
    });

    renderWithQuery(<DataRunsWorkspace />);

    expect(await screen.findByText("运行中")).toBeTruthy();
    expect(screen.getByText("automation")).toBeTruthy();
    expect(screen.getByText("range")).toBeTruthy();
    expect(screen.getByText("end_to_end")).toBeTruthy();
  });

  it("详情展示任务尝试与分区事实，并仅呈现服务端恢复动作", async () => {
    const cancelRun = vi.fn().mockResolvedValue({
      ...runDetail,
      run: { ...runDetail.run, allowed_actions: [], status: "cancelling" },
    });
    useClient({
      cancelRun,
      getRun: vi.fn().mockResolvedValue(runDetail),
      retryRun: vi.fn(),
    });

    renderWithQuery(<DataRunDetailWorkspace runId={runDetail.run.id} />);

    expect(await screen.findByText(/extract\.daily/)).toBeTruthy();
    expect(screen.getByText("Attempt 1")).toBeTruthy();
    expect(screen.getByText("2026-07-29")).toBeTruthy();
    expect(screen.getByRole("button", { name: "取消 Run" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "重跑" })).toBeNull();

    fireEvent.change(screen.getByLabelText("操作原因"), {
      target: { value: "终止错误范围" },
    });
    fireEvent.click(screen.getByRole("button", { name: "取消 Run" }));
    await waitFor(() =>
      expect(cancelRun).toHaveBeenCalledWith(runDetail.run.id, {
        reason: "终止错误范围",
      }),
    );
  });
});

function renderWithQuery(children: ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { mutations: { retry: false }, queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>,
  );
}

function useClient(methods: Partial<DataPlatformClient>) {
  mockedUseDataPlatformClient.mockReturnValue({
    client: methods as DataPlatformClient,
    isAuthenticated: true,
  });
}

const automation: AutomationPolicyRead = {
  allowed_actions: ["view", "pause", "disable", "trigger"],
  asset_key: "cn_a_daily_bars",
  catchup_mode: "latest",
  created_at: "2026-07-30T06:00:00Z",
  created_by: "operator",
  id: "11111111-1111-4111-8111-111111111111",
  last_fire_at: "2026-07-29T10:00:00Z",
  lock_version: 2,
  max_catchup_runs: 1,
  max_concurrent_runs: 1,
  max_lookback_seconds: 86400,
  name: "日 K 收盘同步",
  next_fire_at: "2026-07-30T10:00:00Z",
  overlap_policy: "skip",
  policy_key: "cn-a-daily-close",
  priority: 50,
  recent_audits: [],
  recent_firings: [],
  release_channel: "research",
  revision: 1,
  run_target: "end_to_end",
  scope_template: { time_range: { end: "2026-07-30", start: "2026-07-29" } },
  selection_mode: "range",
  status: "enabled",
  trigger_config: { session_event: "close" },
  trigger_type: "market_calendar",
  updated_at: "2026-07-30T06:00:00Z",
};

const runDetail: DataRunDetailRead = {
  partitions: [
    {
      attempt_count: 1,
      byte_count: 1024,
      error_code: null,
      error_message: null,
      id: "22222222-2222-4222-8222-222222222222",
      logical_partition_key: "2026-07-29",
      partition_key: { trade_date: "2026-07-29" },
      raw_count: 1,
      row_count: 5000,
      source_id: "source-1",
      source_stream_id: "stream-1",
      status: "running",
    },
  ],
  recent_audits: [],
  run: {
    allowed_actions: ["view", "cancel"],
    asset_key: "cn_a_daily_bars",
    automation_policy_id: automation.id,
    automation_policy_revision: automation.revision,
    created_at: "2026-07-30T06:00:00Z",
    degradation_reasons: [],
    degraded: false,
    error_code: null,
    error_message: null,
    finished_at: null,
    id: "33333333-3333-4333-8333-333333333333",
    lock_version: 2,
    parent_run_id: null,
    requested_by: "operator",
    run_target: "end_to_end",
    scope: { time_range: { end: "2026-07-30", start: "2026-07-29" } },
    selection_mode: "range",
    started_at: "2026-07-30T06:01:00Z",
    status: "running",
    summary: {},
    trigger_origin: "automation",
  },
  tasks: [
    {
      attempts: [
        {
          attempt_number: 1,
          error_code: null,
          error_message: null,
          exit_code: null,
          exit_reason: null,
          finished_at: null,
          heartbeat_at: "2026-07-30T06:02:00Z",
          id: "44444444-4444-4444-8444-444444444444",
          lease_acquired_at: "2026-07-30T06:01:00Z",
          lease_expires_at: "2026-07-30T06:06:00Z",
          queue_name: "data",
          resource_usage: {},
          started_at: "2026-07-30T06:01:00Z",
          status: "running",
          task_run_id: "55555555-5555-4555-8555-555555555555",
          worker_id: "worker-1",
        },
      ],
      created_at: "2026-07-30T06:00:00Z",
      error_code: null,
      error_message: null,
      finished_at: null,
      id: "55555555-5555-4555-8555-555555555555",
      next_retry_at: null,
      run_partition_id: "22222222-2222-4222-8222-222222222222",
      sequence: 1,
      started_at: "2026-07-30T06:01:00Z",
      status: "running",
      task_key: "extract.daily",
      task_kind: "extract",
    },
  ],
};
