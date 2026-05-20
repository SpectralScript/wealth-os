import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routerMock = vi.hoisted(() => ({
  refresh: vi.fn(),
  replace: vi.fn(),
}));
const navigationMock = vi.hoisted(() => ({
  pathname: "/dashboard",
  tab: null as string | null,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => navigationMock.pathname,
  useRouter: () => routerMock,
  useSearchParams: () => ({
    get: (key: string) => (key === "tab" ? navigationMock.tab : null),
  }),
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
  beforeEach(() => {
    navigationMock.pathname = "/dashboard";
    navigationMock.tab = null;
    routerMock.refresh.mockClear();
    routerMock.replace.mockClear();
  });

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

  it("使用 shadcn Sidebar 承载所有主页面导航", () => {
    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    expect(screen.getByLabelText("主侧边栏")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "切换侧边栏" }).length).toBeGreaterThan(0);
  });

  it("上方栏只展示当前上下文和页面操作，不重复侧边栏信息", () => {
    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const contextBar = screen.getByLabelText("上下文操作栏");
    expect(within(contextBar).getByText("首页")).toBeTruthy();
    expect(within(contextBar).getByText("今日投资工作台")).toBeTruthy();
    expect(within(contextBar).queryByText("WealthQuant")).toBeNull();
    expect(within(contextBar).queryByText("交易者")).toBeNull();
    expect(within(contextBar).queryByRole("button", { name: "退出登录" })).toBeNull();

    fireEvent.click(within(contextBar).getByRole("button", { name: "刷新当前页面" }));
    expect(routerMock.refresh).toHaveBeenCalledTimes(1);
  });

  it("上方栏会根据当前路由和工作区参数展示上下文", () => {
    navigationMock.pathname = "/research";
    navigationMock.tab = "strategy-validation";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const contextBar = screen.getByLabelText("上下文操作栏");
    expect(within(contextBar).getByText("研究中心")).toBeTruthy();
    expect(within(contextBar).getByText("策略验证")).toBeTruthy();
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

  it("当前工作流中心会在侧边栏导航中高亮", () => {
    navigationMock.pathname = "/research";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const researchLink = screen.getByRole("link", { name: "研究" });
    expect(researchLink.getAttribute("aria-current")).toBe("page");
    expect(researchLink.getAttribute("data-active")).toBe("true");
  });

  it("旧入口或详情页会高亮所属工作流", () => {
    navigationMock.pathname = "/instruments/CN/600000.SS";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    expect(screen.getByRole("link", { name: "研究" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "首页" }).getAttribute("aria-current")).toBeNull();
  });
});
