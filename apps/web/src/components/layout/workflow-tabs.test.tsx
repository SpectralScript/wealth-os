import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const routerMock = vi.hoisted(() => ({
  push: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
}));

import { WorkflowTabs } from "./workflow-tabs";

const items = [
  {
    value: "portfolio",
    label: "组合",
    description: "持仓与现金",
    content: <p>组合内容</p>,
  },
  {
    value: "orders",
    label: "订单",
    description: "草稿与模拟订单",
    content: <p>订单内容</p>,
  },
];

describe("工作流标签", () => {
  it("使用紧凑单选下拉选择工作区，并只渲染当前工作区内容", () => {
    render(
      <WorkflowTabs
        activeTab="portfolio"
        defaultTab="portfolio"
        header={{
          badge: "交易执行",
          description: "将组合、订单和风险检查合并到同一交易链路中。",
          title: "交易中心",
        }}
        items={items}
      />,
    );

    const intro = screen.getByTestId("workflow-intro");
    expect(screen.getByRole("combobox", { name: "选择工作区" })).toBeTruthy();
    expect(intro.contains(screen.getByRole("combobox", { name: "选择工作区" }))).toBe(true);
    expect(screen.queryByText("当前工作区")).toBeNull();
    expect(screen.queryByRole("link", { name: "组合 持仓与现金" })).toBeNull();
    expect(screen.queryByRole("link", { name: "订单 草稿与模拟订单" })).toBeNull();
    expect(screen.queryByText("持仓与现金")).toBeNull();
    expect(screen.queryByText("草稿与模拟订单")).toBeNull();
    expect(screen.getByText("组合内容")).toBeTruthy();
    expect(screen.queryByText("订单内容")).toBeNull();
  });

  it("未知标签会回退到默认工作区", () => {
    render(
      <WorkflowTabs
        activeTab="unknown"
        defaultTab="orders"
        header={{
          badge: "交易执行",
          description: "将组合、订单和风险检查合并到同一交易链路中。",
          title: "交易中心",
        }}
        items={items}
      />,
    );

    expect(screen.getByText("订单内容")).toBeTruthy();
    expect(screen.queryByText("组合内容")).toBeNull();
  });
});
