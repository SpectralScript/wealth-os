import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Button } from "@/components/ui/button";

import { PageIntroCard } from "./page-intro-card";

describe("PageIntroCard", () => {
  it("统一渲染中心页标题、说明、状态和快捷入口", () => {
    render(
      <PageIntroCard
        actions={<Button type="button">查看交易计划</Button>}
        aside={<p>今日风险正常</p>}
        description="汇总今日必须先判断的风险、数据、研究信号、交易计划和复盘事项。"
        title="今日总览"
      />,
    );

    expect(screen.getByRole("heading", { name: "今日总览" })).toBeTruthy();
    expect(screen.getByText("今日风险正常")).toBeTruthy();
    expect(screen.getByText("汇总今日必须先判断的风险、数据、研究信号、交易计划和复盘事项。")).toBeTruthy();

    const actions = screen.getByRole("group", { name: "页面快捷入口" });
    expect(within(actions).getByRole("button", { name: "查看交易计划" })).toBeTruthy();
  });

  it("支持业务页面配置快捷入口标签", () => {
    render(
      <PageIntroCard
        actions={<Button type="button">同步数据</Button>}
        actionsLabel="数据快捷入口"
        description="统一管理数据项、数据源、同步任务和质量问题。"
        title="数据"
      />,
    );

    expect(screen.getByRole("group", { name: "数据快捷入口" })).toBeTruthy();
    expect(screen.queryByRole("group", { name: "页面快捷入口" })).toBeNull();
  });

  it("支持用结构化入口配置生成一致的链接按钮", () => {
    render(
      <PageIntroCard
        actionItems={[
          { href: "/decisions/proposals", label: "进入投资决策" },
          { href: "/risk/issues", label: "检查风控安全", variant: "outline" },
        ]}
        actionsLabel="交易快捷入口"
        description="让交易动作先检查、再确认、可追溯。"
        title="交易"
      />,
    );

    const actions = screen.getByRole("group", { name: "交易快捷入口" });
    expect(within(actions).getByRole("link", { name: "进入投资决策" }).getAttribute("href")).toBe(
      "/decisions/proposals",
    );
    expect(within(actions).getByRole("link", { name: "检查风控安全" }).getAttribute("href")).toBe(
      "/risk/issues",
    );
  });
});
