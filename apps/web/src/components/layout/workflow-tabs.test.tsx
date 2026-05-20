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

describe("中心内容切换", () => {
  it("页面内不再渲染切换下拉，只渲染当前内容", () => {
    render(
      <WorkflowTabs
        activeTab="portfolio"
        defaultTab="portfolio"
        header={{
          description: "将账户与持仓、交易计划和风控检查合并到同一交易链路中。",
          title: "交易",
        }}
        items={items}
      />,
    );

    const intro = screen.getByTestId("workflow-intro");
    const oldAreaTerm = "工作" + "区";
    const oldFlowTerm = "工作" + "流";
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(intro.textContent).not.toContain(oldAreaTerm);
    expect(intro.textContent).not.toContain(oldFlowTerm);
    expect(screen.queryByText(`当前${oldAreaTerm}`)).toBeNull();
    expect(screen.queryByRole("link", { name: "组合 持仓与现金" })).toBeNull();
    expect(screen.queryByRole("link", { name: "订单 草稿与模拟订单" })).toBeNull();
    expect(screen.queryByText("持仓与现金")).toBeNull();
    expect(screen.queryByText("草稿与模拟订单")).toBeNull();
    expect(screen.getByText("组合内容")).toBeTruthy();
    expect(screen.queryByText("订单内容")).toBeNull();
  });

  it("未知标签会回退到默认内容", () => {
    render(
      <WorkflowTabs
        activeTab="unknown"
        defaultTab="orders"
        header={{
          description: "将账户与持仓、交易计划和风控检查合并到同一交易链路中。",
          title: "交易",
        }}
        items={items}
      />,
    );

    expect(screen.getByText("订单内容")).toBeTruthy();
    expect(screen.queryByText("组合内容")).toBeNull();
  });
});
