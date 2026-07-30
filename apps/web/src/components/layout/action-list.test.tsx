import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ActionList } from "./action-list";

describe("ActionList", () => {
  it("用统一结构展示待处理动作和跳转入口", () => {
    render(
      <ActionList
        items={[
          {
            title: "交易安全门已阻断",
            description: "先处理交易保护，再继续任何执行动作。",
            actionLabel: "去处理交易保护",
            href: "/settings/trading-access",
            label: "必须先处理",
            tone: "failed",
          },
          {
            title: "有交易计划等待预检查",
            description: "检查通过后再进入人工确认。",
            href: "/trading/plans",
            label: "交易计划",
            tone: "degraded",
          },
        ]}
      />,
    );

    const firstAction = screen.getByRole("link", { name: /交易安全门已阻断/ });
    expect(firstAction.getAttribute("href")).toBe("/settings/trading-access");
    expect(within(firstAction).getByText("必须先处理")).toBeTruthy();
    expect(within(firstAction).getByText("去处理交易保护")).toBeTruthy();
    expect(within(firstAction).getByText("先处理交易保护，再继续任何执行动作。")).toBeTruthy();
    expect(screen.getByRole("link", { name: /有交易计划等待预检查/ }).getAttribute("href")).toBe(
      "/trading/plans",
    );
  });

  it("没有动作时展示空状态文案", () => {
    render(<ActionList emptyDescription="当前没有必须立即处理的交易事项。" items={[]} />);

    expect(screen.getByRole("heading", { name: "暂无待处理动作" })).toBeTruthy();
    expect(screen.getByText("当前没有必须立即处理的交易事项。")).toBeTruthy();
  });

  it("支持按工作台覆盖空状态标题", () => {
    render(
      <ActionList
        emptyDescription="暂无必须立即处理的研究动作，可以按既定节奏复查标的和策略。"
        emptyTitle="暂无研究待办"
        items={[]}
      />,
    );

    expect(screen.getByRole("heading", { name: "暂无研究待办" })).toBeTruthy();
    expect(screen.queryByRole("heading", { name: "暂无待处理动作" })).toBeNull();
    expect(
      screen.getByText("暂无必须立即处理的研究动作，可以按既定节奏复查标的和策略。"),
    ).toBeTruthy();
  });

  it("没有动作时可以提供低频巡检入口", () => {
    render(
      <ActionList
        emptyActionItems={[
          { href: "/data/quality", label: "检查数据" },
          { href: "/research/signal-desk", label: "复查信号", variant: "outline" },
        ]}
        emptyActionsLabel="待办空态巡检路径"
        emptyDescription="当前没有必须立即处理的事项，可以按既定节奏完成日常巡检。"
        items={[]}
      />,
    );

    const recoveryActions = screen.getByRole("group", { name: "待办空态巡检路径" });
    expect(within(recoveryActions).getByRole("link", { name: "检查数据" }).getAttribute("href")).toBe(
      "/data/quality",
    );
    expect(
      within(recoveryActions).getByRole("link", { name: "复查信号" }).getAttribute("href"),
    ).toBe("/research/signal-desk");
  });
});
