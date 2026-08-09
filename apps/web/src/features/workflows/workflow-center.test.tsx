import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  createWorkflowRun: vi.fn(),
  decideWorkflowApproval: vi.fn(),
  fetchWorkflowCatalog: vi.fn(),
  fetchWorkflowRun: vi.fn(),
  fetchWorkflowRuns: vi.fn(),
  fetchWorkflowSummary: vi.fn(),
  startWorkflowRun: vi.fn(),
}));

vi.mock("@/lib/api/workflows", () => api);
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "token" }),
}));

import type { WorkflowRunRead } from "@/types/workflow";

import { WorkflowCenter } from "./workflow-center";

const run: WorkflowRunRead = {
  id: "run-1",
  run_number: "WR-20260809-ABC12345",
  workflow_id: "WA-WF-11",
  workflow_name: "系统建设与改进",
  object_type: "Change",
  object_id: null,
  object_title: "将 WealthQuant 升级为 WealthOS",
  object_status: "DRAFT",
  status: "OPEN",
  execution_mode: "HUMAN_IN_LOOP",
  as_of: "2026-08-09T12:00:00+08:00",
  result_location: "Git / wealth-os",
  result_write_status: "NOT_STARTED",
  next_action: "核对当前代码和正式规则。",
  review_at: null,
  created_at: "2026-08-09T12:00:00+08:00",
  updated_at: "2026-08-09T12:00:00+08:00",
  trigger_reason: "最新 WealthAtlas 已定义 WealthOS。",
  expected_outcome: "建立核心数字运行平台。",
  allowed_scope: "当前仓库。",
  completion_criteria: "通过测试并回读。",
  source_ids: ["WA-ARCH-20260809-04"],
  input_versions: { atlas: "WA-OPS-20260809-11" },
  unknowns: [],
  result_object_id: null,
  result_object_version: null,
  result_object_status: null,
  result_read_at: null,
  started_at: null,
  completed_at: null,
  tasks: [
    {
      id: "task-1",
      sequence: 1,
      title: "定义系统问题",
      description: "记录问题与目标。",
      execution_mode: "HUMAN_IN_LOOP",
      planned_actor: "WealthOS + Human",
      actual_actor: null,
      status: "PENDING",
      completion_evidence: null,
      output_refs: [],
      error_message: null,
      started_at: null,
      completed_at: null,
      created_at: "2026-08-09T12:00:00+08:00",
      updated_at: "2026-08-09T12:00:00+08:00",
    },
  ],
  approvals: [],
  audit_events: [
    {
      id: "audit-1",
      task_id: null,
      actor_type: "HUMAN",
      actor_id: "user-1",
      action: "workflow_run.created",
      message: "已创建系统建设与改进 WorkflowRun。",
      details: {},
      occurred_at: "2026-08-09T12:00:00+08:00",
    },
  ],
};

const catalog = [
  {
    workflow_id: "WA-WF-11" as const,
    name: "系统建设与改进",
    purpose: "受控建设平台。",
    default_result_location: "Git / wealth-os",
    steps: [
      {
        sequence: 1,
        title: "定义系统问题",
        description: "记录问题与目标。",
        execution_mode: "HUMAN_IN_LOOP" as const,
        planned_actor: "WealthOS + Human",
      },
    ],
  },
];

describe("工作流运行中心", () => {
  beforeEach(() => {
    api.fetchWorkflowCatalog.mockResolvedValue(catalog);
    api.fetchWorkflowRuns.mockResolvedValue([run]);
    api.fetchWorkflowSummary.mockResolvedValue({
      total: 1,
      open: 1,
      in_review: 0,
      waiting_human: 0,
      blocked: 0,
      completed_today: 0,
    });
    api.fetchWorkflowRun.mockResolvedValue(run);
    api.startWorkflowRun.mockResolvedValue({ ...run, status: "IN_REVIEW" });
    api.createWorkflowRun.mockResolvedValue(run);
    api.decideWorkflowApproval.mockResolvedValue({});
  });

  it("展示运行身份、正式结果位置、步骤与唯一下一步", async () => {
    render(<WorkflowCenter />);

    expect(await screen.findByText("WR-20260809-ABC12345")).toBeTruthy();
    const detail = await screen.findByText("运行详情");
    const panel = detail.closest("div")?.parentElement?.parentElement;
    expect(panel).toBeTruthy();
    expect(screen.getAllByText(/系统建设与改进/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Git / wealth-os").length).toBeGreaterThan(0);
    expect(screen.getAllByText("核对当前代码和正式规则。").length).toBeGreaterThan(0);
    expect(screen.getByText("1. 定义系统问题")).toBeTruthy();
  });

  it("从 OPEN 状态启动 WorkflowRun", async () => {
    render(<WorkflowCenter />);

    const start = await screen.findByRole("button", { name: /开始运行/ });
    fireEvent.click(start);

    await waitFor(() => {
      expect(api.startWorkflowRun).toHaveBeenCalledWith(
        "token",
        "run-1",
        "定义系统问题",
      );
    });
  });

  it("创建对话框使用带标签的 shadcn 表单", async () => {
    render(<WorkflowCenter />);

    fireEvent.click((await screen.findAllByRole("button", { name: "发起工作流" }))[0]);
    const dialog = screen.getByRole("dialog");
    expect(within(dialog).getByLabelText("对象类型")).toBeTruthy();
    expect(within(dialog).getByLabelText("对象")).toBeTruthy();
    expect(within(dialog).getByLabelText("触发原因")).toBeTruthy();
    expect(within(dialog).getByLabelText("预期产物")).toBeTruthy();
    expect(within(dialog).getByLabelText("完成标准")).toBeTruthy();
    expect(within(dialog).getByLabelText("唯一下一步")).toBeTruthy();
  });
});
