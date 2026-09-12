import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";

import { FoundationHomeWorkspace } from "./foundation-home-workspace";
import { ModuleFoundationWorkspace } from "./module-foundation-workspace";

describe("WealthOS 产品框架与开发阶段隔离", () => {
  it("产品模块注册表不携带 OS-P01—OS-P07 工程阶段", () => {
    expect(JSON.stringify(foundationModuleDefinitions)).not.toMatch(/OS0[1-7]/);
  });

  it("工作台展示真实投资管理闭环而不是开发路线", () => {
    render(<FoundationHomeWorkspace />);

    expect(screen.getByRole("heading", { name: "投资管理闭环" })).toBeTruthy();
    expect(screen.getByText("人工决策")).toBeTruthy();
    expect(screen.getByText("外部事实与对账")).toBeTruthy();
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
