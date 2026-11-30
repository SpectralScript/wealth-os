import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";

import { FoundationHomeWorkspace } from "./foundation-home-workspace";
import { ModuleFoundationWorkspace } from "./module-foundation-workspace";

describe("WealthOS 产品框架与开发阶段隔离", () => {
  it("产品模块注册表不携带 OS-P01—OS-P07 工程阶段", () => {
    expect(JSON.stringify(foundationModuleDefinitions)).not.toMatch(/OS0[1-7]/);
  });

  it("首页呈现投资工作并保留运行概览入口", () => {
    render(<FoundationHomeWorkspace />);

    expect(screen.getByRole("heading", { name: "工作台" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "策略看板" }).getAttribute("href")).toBe("/quant/strategy-boards");
    expect(screen.getByRole("link", { name: "纯量化回测" }).getAttribute("href")).toBe("/quant/experiments?view=backtest");
    expect(screen.getByRole("link", { name: "券商流水" }).getAttribute("href")).toBe("/decisions/external-facts");
    expect(screen.getByRole("link", { name: "运行概览" }).getAttribute("href")).toBe("/tasks/overview");
    expect(screen.queryByText(/OS0[1-7]/)).toBeNull();
  });

  it("业务工作区不展示工程阶段徽标或开发轮次", () => {
    render(<ModuleFoundationWorkspace activeWorkspace="models" moduleKey="quant" />);

    expect(screen.getByRole("heading", { name: "模型评估" })).toBeTruthy();
    expect(screen.queryByText(/OS0[1-7]/)).toBeNull();
    expect(screen.queryByText(/具体开发任务接入/)).toBeNull();
  });
});
