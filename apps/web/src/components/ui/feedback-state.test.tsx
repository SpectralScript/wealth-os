import Link from "next/link";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { EmptyActionGroup, EmptyState } from "./feedback-state";

describe("EmptyState", () => {
  it("渲染统一的下一步操作区", () => {
    render(
      <EmptyState
        action={<Link href="/reviews/periodic">开始复盘</Link>}
        title="暂无复盘记录"
      >
        完成当天交易后，先补一条每日复盘。
      </EmptyState>,
    );

    expect(screen.getByText("暂无复盘记录")).toBeTruthy();
    expect(screen.getByText("完成当天交易后，先补一条每日复盘。")).toBeTruthy();
    expect(screen.getByRole("link", { name: "开始复盘" }).getAttribute("href")).toBe(
      "/reviews/periodic",
    );
  });

  it("支持用结构化动作配置生成恢复路径按钮", () => {
    render(
      <EmptyState
        actionItems={[
          { href: "/data/sources", label: "同步成交与资金" },
          { href: "/reviews/decisions", label: "查看交易复盘", variant: "outline" },
        ]}
        title="暂无绩效归因数据"
      >
        先同步成交、资金和费用，再回到交易复盘核对收益来源。
      </EmptyState>,
    );

    expect(screen.getByRole("heading", { name: "暂无绩效归因数据" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "同步成交与资金" }).getAttribute("href")).toBe(
      "/data/sources",
    );
    expect(screen.getByRole("link", { name: "查看交易复盘" }).getAttribute("href")).toBe(
      "/reviews/decisions",
    );
  });

  it("为结构化恢复动作提供可访问的命名区域", () => {
    render(
      <EmptyState
        actionsLabel="绩效恢复路径"
        actionItems={[
          { href: "/data/sources", label: "同步成交与资金" },
          { href: "/reviews/decisions", label: "查看交易复盘" },
        ]}
        title="暂无绩效归因数据"
      >
        先同步成交、资金和费用，再回到交易复盘核对收益来源。
      </EmptyState>,
    );

    const recoveryActions = screen.getByRole("group", { name: "绩效恢复路径" });
    expect(within(recoveryActions).getByRole("link", { name: "同步成交与资金" })).toBeTruthy();
    expect(within(recoveryActions).getByRole("link", { name: "查看交易复盘" })).toBeTruthy();
  });

  it("提供统一的空态动作布局", () => {
    render(
      <EmptyActionGroup className="justify-center">
        <Link href="/data/sources">同步数据</Link>
        <Link href="/research/watchlists">查看观察清单</Link>
      </EmptyActionGroup>,
    );

    const actionGroup = screen.getByRole("link", { name: "同步数据" }).parentElement;
    expect(actionGroup?.className).toContain("flex flex-col gap-2 sm:flex-row");
    expect(actionGroup?.className).toContain("justify-center");
  });

  it("为空态动作组提供默认可访问名称", () => {
    render(
      <EmptyActionGroup>
        <Link href="/data/sources">同步数据</Link>
      </EmptyActionGroup>,
    );

    expect(
      within(screen.getByRole("group", { name: "空态恢复路径" })).getByRole("link", {
        name: "同步数据",
      }),
    ).toBeTruthy();
  });
});
