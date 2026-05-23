import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routerMock = vi.hoisted(() => ({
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
    routerMock.replace.mockClear();
  });

  it("将主导航收敛为六个一级入口", () => {
    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const primaryNav = screen.getByLabelText("一级导航");
    expect(within(primaryNav).getByRole("link", { name: "今日总览" }).getAttribute("href")).toBe("/dashboard");
    expect(within(primaryNav).getByRole("button", { name: "研究" })).toBeTruthy();
    expect(within(primaryNav).getByRole("button", { name: "交易" })).toBeTruthy();
    expect(within(primaryNav).getByRole("button", { name: "复盘" })).toBeTruthy();
    expect(within(primaryNav).getByRole("button", { name: "数据" })).toBeTruthy();
    expect(within(primaryNav).getByRole("button", { name: "设置" })).toBeTruthy();
    expect(within(primaryNav).queryByRole("link", { name: "研究" })).toBeNull();
    expect(within(primaryNav).queryByRole("link", { name: "交易" })).toBeNull();
    expect(within(primaryNav).queryByRole("link", { name: "复盘" })).toBeNull();
    expect(within(primaryNav).queryByRole("link", { name: "数据" })).toBeNull();
    expect(within(primaryNav).queryByRole("link", { name: "设置" })).toBeNull();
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

  it("上方栏使用面包屑展示当前位置，不重复侧边栏信息", () => {
    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const contextBar = screen.getByLabelText("上下文操作栏");
    const breadcrumb = within(contextBar).getByLabelText("所在页面");
    expect(within(breadcrumb).queryByText("首页")).toBeNull();
    expect(within(breadcrumb).getByRole("link", { name: "今日总览" }).getAttribute("href")).toBe("/dashboard");
    expect(
      within(breadcrumb)
        .getAllByText("今日总览")
        .find((item) => item.getAttribute("aria-current") === "page"),
    ).toBeTruthy();
    expect(within(contextBar).queryByText("WealthQuant")).toBeNull();
    expect(within(contextBar).queryByText("交易者")).toBeNull();
    expect(within(contextBar).queryByRole("button", { name: "退出登录" })).toBeNull();
    expect(within(contextBar).queryByRole("button", { name: "刷新当前页面" })).toBeNull();
  });

  it("根路径在上下文中明确展示为首页", () => {
    navigationMock.pathname = "/";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const contextBar = screen.getByLabelText("上下文操作栏");
    const breadcrumb = within(contextBar).getByLabelText("所在页面");
    expect(within(breadcrumb).getByText("首页")).toBeTruthy();
    expect(within(breadcrumb).getByText("公开概览").getAttribute("aria-current")).toBe("page");
  });

  it("上方栏面包屑会根据当前路由和页面参数展示上下文", () => {
    navigationMock.pathname = "/research";
    navigationMock.tab = "strategy-validation";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const contextBar = screen.getByLabelText("上下文操作栏");
    const breadcrumb = within(contextBar).getByLabelText("所在页面");
    expect(within(breadcrumb).getByRole("link", { name: "研究" }).getAttribute("href")).toBe("/research");
    expect(within(breadcrumb).getByText("策略验证").getAttribute("aria-current")).toBe("page");
  });

  it("页面内容中不会渲染额外的二级菜单交互", () => {
    render(
      <MainShell>
        <button type="button">页面内容</button>
      </MainShell>,
    );

    fireEvent.mouseDown(screen.getByText("页面内容"));
    expect(screen.queryByRole("group", { name: "二级导航" })).toBeNull();
  });

  it("当前中心会在侧边栏导航中高亮", () => {
    navigationMock.pathname = "/research";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const researchButton = screen.getByRole("button", { name: "研究" });
    expect(researchButton.getAttribute("data-active")).toBe("true");
    expect(researchButton.getAttribute("aria-expanded")).toBe("true");
  });

  it("旧入口或详情页会高亮所属中心", () => {
    navigationMock.pathname = "/instruments/CN/600000.SS";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    expect(screen.getByRole("button", { name: "研究" }).getAttribute("data-active")).toBe("true");
    expect(screen.getByRole("link", { name: "今日总览" }).getAttribute("aria-current")).toBeNull();
  });

  it("侧边栏承载当前中心的二级入口，并且界面不出现旧称呼文案", () => {
    navigationMock.pathname = "/research";
    navigationMock.tab = "strategy-validation";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const researchSubNav = screen.getByLabelText("研究二级导航");
    expect(within(researchSubNav).getAllByRole("link")).toHaveLength(6);
    expect(within(researchSubNav).getByRole("link", { name: "研究概览" }).getAttribute("href")).toBe("/research?tab=overview");
    expect(within(researchSubNav).getByRole("link", { name: "策略验证" }).getAttribute("href")).toBe("/research?tab=strategy-validation");
    expect(within(researchSubNav).getByRole("link", { name: "策略验证" }).getAttribute("data-active")).toBe("true");

    const oldAreaTerm = "工作" + "区";
    const oldFlowTerm = "工作" + "流";
    expect(screen.queryByText(oldAreaTerm)).toBeNull();
    expect(screen.queryByText(oldFlowTerm)).toBeNull();
    expect(screen.queryByText(`当前${oldAreaTerm}`)).toBeNull();
    expect(screen.queryByRole("combobox", { name: `选择${oldAreaTerm}` })).toBeNull();
  });

  it("一级菜单支持折叠和展开二级入口", () => {
    navigationMock.pathname = "/research";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    expect(screen.getByLabelText("研究二级导航")).toBeTruthy();
    const collapseButton = screen.getByRole("button", { name: "收起研究菜单" });
    expect(collapseButton.getAttribute("class")).not.toContain("md:opacity-0");

    fireEvent.click(collapseButton);
    expect(screen.queryByLabelText("研究二级导航")).toBeNull();
    expect(screen.getByRole("button", { name: "展开研究菜单" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "展开研究菜单" }));
    expect(screen.getByLabelText("研究二级导航")).toBeTruthy();
  });

  it("点击一级菜单本身也可以折叠和展开二级入口", () => {
    navigationMock.pathname = "/research";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const researchButton = screen.getByRole("button", { name: "研究" });
    expect(researchButton.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByLabelText("研究二级导航")).toBeTruthy();

    fireEvent.click(researchButton);
    expect(researchButton.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByLabelText("研究二级导航")).toBeNull();

    fireEvent.click(researchButton);
    expect(researchButton.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByLabelText("研究二级导航")).toBeTruthy();
  });

  it("侧边栏显示二级入口数量，并提供侧边栏收起动作", () => {
    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    expect(screen.getByLabelText("研究包含 6 个入口")).toBeTruthy();
    expect(screen.getByLabelText("数据包含 2 个入口")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "质量监控" })).toBeNull();
    expect(screen.getByRole("button", { name: "收起侧边栏" })).toBeTruthy();
  });

  it("路由切换到其他中心时会自动展开对应一级菜单", () => {
    navigationMock.pathname = "/research";
    const { rerender } = render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    expect(screen.getByLabelText("研究二级导航")).toBeTruthy();

    navigationMock.pathname = "/data";
    rerender(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    expect(screen.getByLabelText("数据二级导航")).toBeTruthy();
  });
});
