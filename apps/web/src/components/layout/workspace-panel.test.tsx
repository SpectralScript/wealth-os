import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

import {
  WorkspaceInfoTile,
  WorkspaceMetric,
  WorkspacePanel,
  WorkspaceSection,
  WorkspaceStatusTile,
} from "./workspace-panel";

describe("WorkspacePanel", () => {
  it("统一渲染业务中心工作台的标题、徽标、控件和内容", () => {
    render(
      <WorkspacePanel
        badge={<Badge variant="secondary">待处理</Badge>}
        controls={<Button type="button">刷新</Button>}
        controlsTestId="demo-workspace-controls"
        description="围绕数据、风控、计划和复盘组织低频投资动作。"
        headerActions={<Button type="button" variant="outline">返回今日任务</Button>}
        testId="demo-workspace-card"
        title="交易计划"
      >
        <p>计划列表</p>
      </WorkspacePanel>,
    );

    const panel = screen.getByTestId("demo-workspace-card");
    expect(within(panel).getByRole("heading", { name: "交易计划" })).toBeTruthy();
    expect(within(panel).getByText("围绕数据、风控、计划和复盘组织低频投资动作。")).toBeTruthy();
    expect(within(panel).getByText("待处理")).toBeTruthy();
    expect(within(panel).getByRole("button", { name: "返回今日任务" })).toBeTruthy();
    expect(within(screen.getByTestId("demo-workspace-controls")).getByRole("button", { name: "刷新" })).toBeTruthy();
    expect(within(panel).getByRole("group", { name: "工作台筛选与操作" })).toBeTruthy();
    expect(within(panel).getByText("计划列表")).toBeTruthy();
  });

  it("支持业务工作台为控件区配置清晰标签", () => {
    render(
      <WorkspacePanel
        controls={<Button type="button">切换交易日</Button>}
        controlsLabel="交易范围筛选"
        description="按账户、组合和交易日过滤交易工作区。"
        title="交易概览"
      >
        <p>交易内容</p>
      </WorkspacePanel>,
    );

    const controls = screen.getByRole("group", { name: "交易范围筛选" });
    expect(within(controls).getByRole("button", { name: "切换交易日" })).toBeTruthy();
  });

  it("统一渲染章节和指标块，并支持业务测试标识", () => {
    render(
      <WorkspaceSection
        description="仅展示需要今天决策的事项。"
        testId="demo-section"
        title="今日重点"
        titleTestId="demo-section-title"
      >
        <WorkspaceMetric detail="较昨日增加 1 项" label="待确认计划" value={3} />
      </WorkspaceSection>,
    );

    const section = screen.getByTestId("demo-section");
    expect(screen.getByTestId("demo-section-title").textContent).toBe("今日重点");
    expect(within(section).getByText("仅展示需要今天决策的事项。")).toBeTruthy();
    expect(within(section).getByText("待确认计划")).toBeTruthy();
    expect(within(section).getByText("3")).toBeTruthy();
    expect(within(section).getByText("较昨日增加 1 项")).toBeTruthy();
    expect(within(section).getByText("待确认计划").tagName).toBe("DT");
    expect(within(section).getByText("3").tagName).toBe("DD");
  });

  it("统一渲染带状态的轻量信息块", () => {
    render(
      <WorkspaceStatusTile
        detail="最近检查 2026-06-04 09:30"
        label="备份保护"
        status="待配置"
        tone="degraded"
      />,
    );

    expect(screen.getByText("备份保护")).toBeTruthy();
    expect(screen.getByText("待配置")).toBeTruthy();
    expect(screen.getByText("最近检查 2026-06-04 09:30")).toBeTruthy();
  });

  it("统一渲染只读信息块", () => {
    render(
      <WorkspaceInfoTile detail="仅用于审计和权限判断" label="显示名称" value="设置管理员" />,
    );

    expect(screen.getByText("显示名称")).toBeTruthy();
    expect(screen.getByText("设置管理员")).toBeTruthy();
    expect(screen.getByText("仅用于审计和权限判断")).toBeTruthy();
    expect(screen.getByText("显示名称").tagName).toBe("DT");
    expect(screen.getByText("设置管理员").tagName).toBe("DD");
  });
});
