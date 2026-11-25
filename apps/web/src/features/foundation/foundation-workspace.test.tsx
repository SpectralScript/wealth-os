import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";

import { FoundationHomeWorkspace } from "./foundation-home-workspace";
import { ModuleFoundationWorkspace } from "./module-foundation-workspace";

vi.mock("@/features/run-workbench/run-workbench", () => ({
  RunWorkbench: () => <section aria-label="运行摘要" />,
}));

describe("WealthOS 产品框架与开发阶段隔离", () => {
  it("产品模块注册表不携带 OS-P01—OS-P07 工程阶段", () => {
    expect(JSON.stringify(foundationModuleDefinitions)).not.toMatch(/OS0[1-7]/);
  });

  it("工作台保留核心运行入口，隐藏工程阶段和占位状态", () => {
    render(<FoundationHomeWorkspace />);

    expect(screen.getByRole("heading", { name: "运行工作台" })).toBeTruthy();
    expect(screen.getByRole("region", { name: "运行摘要" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "运行控制台" }).getAttribute("href")).toBe("/tasks/runs");
    expect(screen.queryByText("框架就绪")).toBeNull();
    expect(screen.queryByText(/OS0[1-7]/)).toBeNull();
    expect(screen.queryByText("开放式工作流")).toBeNull();
  });

  it("业务工作区不展示工程阶段徽标或开发轮次", () => {
    render(<ModuleFoundationWorkspace activeWorkspace="models" moduleKey="quant" />);

    expect(screen.getByRole("heading", { name: "模型评估" })).toBeTruthy();
    expect(screen.queryByText(/OS0[1-7]/)).toBeNull();
    expect(screen.queryByText(/具体开发任务接入/)).toBeNull();
  });
});
