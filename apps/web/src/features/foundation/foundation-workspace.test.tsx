import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";

import { FoundationHomeWorkspace } from "./foundation-home-workspace";
import { ModuleFoundationWorkspace } from "./module-foundation-workspace";

describe("WealthOS 产品框架与开发阶段隔离", () => {
  it("产品模块注册表不携带 OS-P01—OS-P07 工程阶段", () => {
    expect(JSON.stringify(foundationModuleDefinitions)).not.toMatch(/OS0[1-7]/);
  });

  it("首页串联观察、验证、实盘与复盘", () => {
    render(<FoundationHomeWorkspace />);
    const tasks = screen.getByRole("region", { name: "研究机会与实盘计划" });
    expect(tasks.firstElementChild?.getAttribute("data-grid-layout")).toBe("pair");
    expect(screen.getByRole("heading", { level: 2, name: "实盘计划" })).toBeTruthy();

    expect(screen.getByRole("heading", { name: "工作台" })).toBeTruthy();
    expect(screen.getByRole("link",{name:"实盘跟踪"}).getAttribute("href")).toBe("/portfolio/resonance?mode=live");
    expect(screen.getByRole("link",{name:"市场驾驶舱"})).toBeTruthy();
    expect(screen.queryByRole("link",{name:"模拟运行"})).toBeNull();
    expect(screen.getByRole("link",{name:"历史回放"})).toBeTruthy();
    expect(screen.getByRole("link",{name:"决策复盘"})).toBeTruthy();
    expect(screen.getByRole("link", { name: "流水与对账" }).getAttribute("href")).toBe("/decisions/external-facts");
    expect(screen.getByRole("link", { name: "日常研究" }).getAttribute("href")).toBe("/research/daily");
    expect(screen.queryByText(/OS0[1-7]/)).toBeNull();
  });

  it("业务工作区不展示工程阶段徽标或开发轮次", () => {
    render(<ModuleFoundationWorkspace activeWorkspace="models" moduleKey="quant" />);

    expect(screen.getByRole("heading", { name: "模型评估" })).toBeTruthy();
    expect(screen.queryByText(/OS0[1-7]/)).toBeNull();
    expect(screen.queryByText(/具体开发任务接入/)).toBeNull();
  });
});
