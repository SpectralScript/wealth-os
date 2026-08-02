import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routerMock = vi.hoisted(() => ({
  replace: vi.fn(),
}));
const navigationMock = vi.hoisted(() => ({
  pathname: "/dashboard",
}));

vi.mock("next/navigation", () => ({
  usePathname: () => navigationMock.pathname,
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

import { Button } from "@/components/ui/button";

import { MainShell } from "./main-shell";

describe("主应用导航", () => {
  beforeEach(() => {
    navigationMock.pathname = "/dashboard";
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
    expect(within(contextBar).queryByLabelText("每日投资操作")).toBeNull();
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
    navigationMock.pathname = "/research/strategy-validation";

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

  it("上方栏提供适合中低频投资者的每日操作入口", () => {
    navigationMock.pathname = "/trading/plans";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const contextBar = screen.getByLabelText("上下文操作栏");
    const dailyActions = within(contextBar).getByLabelText("每日投资操作");
    expect(within(dailyActions).getByText("今日操作")).toBeTruthy();
    expect(
      within(dailyActions).getByText(
        "按账户、目标、计划、风控、执行和成交顺序处理交易。",
      ),
    ).toBeTruthy();
    expect(within(dailyActions).getByRole("link", { name: "数据核验" }).getAttribute("href")).toBe("/data/assets");
    expect(within(dailyActions).getByRole("link", { name: "风险检查" }).getAttribute("href")).toBe("/trading/risk");
    expect(within(dailyActions).getByRole("link", { name: "交易计划" }).getAttribute("href")).toBe("/trading/plans");
    expect(within(dailyActions).getByRole("link", { name: "收盘复盘" }).getAttribute("href")).toBe(
      "/reviews/journal",
    );
  });

  it("每日操作入口会根据当前中心优先排列下一步", () => {
    navigationMock.pathname = "/trading/plans";

    const { rerender } = render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    let dailyActions = within(screen.getByLabelText("上下文操作栏")).getByLabelText("每日投资操作");
    expect(within(dailyActions).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "风险检查",
      "交易计划",
      "数据核验",
      "收盘复盘",
    ]);

    navigationMock.pathname = "/reviews/journal";
    rerender(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    dailyActions = within(screen.getByLabelText("上下文操作栏")).getByLabelText("每日投资操作");
    expect(within(dailyActions).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "收盘复盘",
      "交易计划",
      "风险检查",
      "数据核验",
    ]);
  });

  it("页面内容中不会渲染额外的二级菜单交互", () => {
    render(
      <MainShell>
        <Button type="button">页面内容</Button>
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
    navigationMock.pathname = "/research/strategy-validation";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const researchSubNav = screen.getByLabelText("研究二级导航");
    expect(within(researchSubNav).getAllByRole("link")).toHaveLength(7);
    expect(within(researchSubNav).getByRole("link", { name: "研究概览" }).getAttribute("href")).toBe("/research/overview");
    expect(within(researchSubNav).getByRole("link", { name: "数据证据" }).getAttribute("href")).toBe("/research/data-context");
    expect(within(researchSubNav).getByRole("link", { name: "策略验证" }).getAttribute("href")).toBe("/research/strategy-validation");
    expect(within(researchSubNav).getByRole("link", { name: "策略验证" }).getAttribute("data-active")).toBe("true");

    const oldAreaTerm = "工作" + "区";
    const oldFlowTerm = "工作" + "流";
    expect(screen.queryByText(oldAreaTerm)).toBeNull();
    expect(screen.queryByText(oldFlowTerm)).toBeNull();
    expect(screen.queryByText(`当前${oldAreaTerm}`)).toBeNull();
    expect(screen.queryByRole("combobox", { name: `选择${oldAreaTerm}` })).toBeNull();
  });

  it("数据证据页面在面包屑中使用当前页面名称", () => {
    navigationMock.pathname = "/research/data-context";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const breadcrumb = within(screen.getByLabelText("上下文操作栏")).getByLabelText("所在页面");
    expect(within(breadcrumb).getByText("数据证据").getAttribute("aria-current")).toBe("page");
  });

  it("复盘导航使用交易复盘，避免与绩效归因混淆", () => {
    navigationMock.pathname = "/reviews/trades";

    render(
      <MainShell>
        <div>内容</div>
      </MainShell>,
    );

    const reviewsSubNav = screen.getByLabelText("复盘二级导航");
    expect(within(reviewsSubNav).getByRole("link", { name: "交易复盘" })).toBeTruthy();
    expect(within(reviewsSubNav).queryByText("交易归因")).toBeNull();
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

    expect(screen.getByLabelText("研究包含 7 个入口")).toBeTruthy();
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

    const dataSubNav = screen.getByLabelText("数据二级导航");
    expect(within(dataSubNav).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "外部数据源",
      "标准数据",
    ]);
  });
});
