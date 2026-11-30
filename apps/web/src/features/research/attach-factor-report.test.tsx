import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { addResearchReference, fetchResearchProjects, type ResearchProject, type ResearchReference } from "@/lib/api/research-projects";

import { AttachFactorReport } from "./attach-factor-report";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ user: { id: "sample-owner", roles: ["researcher"] } }),
}));
vi.mock("@/lib/api/research-projects", () => ({ fetchResearchProjects: vi.fn(), addResearchReference: vi.fn() }));

it("报告只写入主动选中的可编辑项目，保留原运行编号", async () => {
  vi.mocked(fetchResearchProjects).mockResolvedValue({ items: [
    { id: "editable", title: "轮动研究", can_manage: true } as ResearchProject,
    { id: "read-only", title: "只读项目", can_manage: false } as ResearchProject,
  ], next_cursor: null });
  vi.mocked(addResearchReference).mockResolvedValue({ state: "available" } as ResearchReference);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <AttachFactorReport runId="saved-run" token="sample-token" title="相对强度验证" />
    </QueryClientProvider>,
  );
  expect(fetchResearchProjects).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "加入研究项目" }));
  const submit = screen.getByRole<HTMLButtonElement>("button", { name: "保存量化引用" });
  expect(submit.disabled).toBe(true);
  const project = await screen.findByRole("combobox", { name: "研究项目" });
  fireEvent.pointerDown(project, { button: 0, pointerType: "mouse", ctrlKey: false });
  expect(screen.queryByRole("option", { name: "只读项目" })).toBeNull();
  fireEvent.click(await screen.findByRole("option", { name: "轮动研究" }));
  fireEvent.click(submit);
  const saved = await screen.findByRole("link", { name: "查看项目中的引用" });
  expect(saved.getAttribute("href")).toBe("/research/projects/editable#references");
  expect(addResearchReference).toHaveBeenCalledExactlyOnceWith("sample-token", "editable", {
    kind: "quant", run_id: "saved-run", title: "相对强度验证",
  });
});
