import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

const routerMock = vi.hoisted(() => ({
  replace: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => routerMock,
}));

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    signOut: vi.fn(),
    user: {
      display_name: "交易者",
      email: "trader@example.com",
    },
  }),
}));

import { MainShell } from "./main-shell";

describe("主应用导航", () => {
  it("保留高频一级入口，并把低频页面归纳到二级菜单", () => {
    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const primaryNav = screen.getByLabelText("一级导航");
    expect(within(primaryNav).getAllByRole("link")).toHaveLength(7);
    expect(within(primaryNav).getByRole("link", { name: "首页" }).getAttribute("href")).toBe("/dashboard");
    expect(within(primaryNav).getByRole("link", { name: "市场" }).getAttribute("href")).toBe("/markets");
    expect(within(primaryNav).getByRole("link", { name: "自选股" }).getAttribute("href")).toBe("/watchlists");
    expect(within(primaryNav).getByRole("link", { name: "策略" }).getAttribute("href")).toBe("/strategies");
    expect(within(primaryNav).getByRole("link", { name: "组合" }).getAttribute("href")).toBe("/portfolio");
    expect(within(primaryNav).getByRole("link", { name: "订单" }).getAttribute("href")).toBe("/orders");
    expect(within(primaryNav).getByRole("link", { name: "风险" }).getAttribute("href")).toBe("/risk");
    expect(within(primaryNav).queryByRole("link", { name: "证券库" })).toBeNull();
    expect(within(primaryNav).queryByRole("link", { name: "系统" })).toBeNull();

    const secondaryNav = screen.getByLabelText("二级导航");
    expect(within(secondaryNav).getByText("研究")).toBeTruthy();
    expect(within(secondaryNav).getByText("数据")).toBeTruthy();
    expect(within(secondaryNav).getByText("管理")).toBeTruthy();
    expect(within(secondaryNav).getByRole("link", { name: "复盘" }).getAttribute("href")).toBe("/reviews");
    expect(within(secondaryNav).getByRole("link", { name: "证券库" }).getAttribute("href")).toBe("/instruments");
    expect(within(secondaryNav).getByRole("link", { name: "系统" }).getAttribute("href")).toBe("/system");
  });
});
