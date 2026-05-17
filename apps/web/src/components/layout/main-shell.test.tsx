import { fireEvent, render, screen, within } from "@testing-library/react";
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
  it("将主导航收敛为六个工作流中心", () => {
    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const primaryNav = screen.getByLabelText("一级导航");
    expect(within(primaryNav).getAllByRole("link")).toHaveLength(6);
    expect(within(primaryNav).getByRole("link", { name: "首页" }).getAttribute("href")).toBe("/dashboard");
    expect(within(primaryNav).getByRole("link", { name: "研究" }).getAttribute("href")).toBe("/research");
    expect(within(primaryNav).getByRole("link", { name: "交易" }).getAttribute("href")).toBe("/trading");
    expect(within(primaryNav).getByRole("link", { name: "复盘" }).getAttribute("href")).toBe("/reviews");
    expect(within(primaryNav).getByRole("link", { name: "数据" }).getAttribute("href")).toBe("/data");
    expect(within(primaryNav).getByRole("link", { name: "设置" }).getAttribute("href")).toBe("/settings");
    expect(within(primaryNav).queryByRole("link", { name: "市场" })).toBeNull();
    expect(within(primaryNav).queryByRole("link", { name: "组合" })).toBeNull();
    expect(within(primaryNav).queryByRole("link", { name: "证券库" })).toBeNull();
    expect(within(primaryNav).queryByRole("link", { name: "系统" })).toBeNull();
    expect(screen.queryByLabelText("二级导航")).toBeNull();
  });

  it("工作流导航不会渲染需要额外交互的二级菜单", () => {
    render(
      <MainShell>
        <button type="button">页面内容</button>
      </MainShell>,
    );

    fireEvent.mouseDown(screen.getByText("页面内容"));
    expect(screen.queryByRole("group", { name: "二级导航" })).toBeNull();
  });
});
