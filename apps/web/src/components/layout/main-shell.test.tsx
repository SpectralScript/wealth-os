import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routerMock = vi.hoisted(() => ({ replace: vi.fn() }));
const navigationMock = vi.hoisted(() => ({ pathname: "/dashboard" }));

vi.mock("next/navigation", () => ({
  usePathname: () => navigationMock.pathname,
  useRouter: () => routerMock,
}));

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    signOut: vi.fn(),
    user: { display_name: "投资者", email: "investor@example.com" },
  }),
}));

import { MainShell } from "./main-shell";

describe("WealthOS 主应用导航", () => {
  beforeEach(() => {
    navigationMock.pathname = "/dashboard";
    routerMock.replace.mockClear();
  });

  it("按 WealthAtlas 信息架构展示十一个一级入口", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    ["今日", "工作流", "市场", "研究", "证券", "量化", "组合", "风险", "决策与复盘", "学习", "系统"]
      .forEach((label) => expect(within(nav).getByText(label)).toBeTruthy());
    expect(within(nav).getAllByRole("link").length + within(nav).getAllByRole("button").length).toBeGreaterThanOrEqual(11);
  });

  it("显示 WealthOS 品牌与 WealthAtlas 数字平台定位", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const sidebar = screen.getByLabelText("主侧边栏");
    expect(within(sidebar).getByText("WealthOS")).toBeTruthy();
    expect(within(sidebar).getByText("WealthAtlas 数字平台")).toBeTruthy();
  });

  it("今日页面高亮今日且不重复渲染快捷操作", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    expect(within(nav).getByRole("link", { name: "今日" }).getAttribute("aria-current")).toBe("page");
    expect(screen.queryByLabelText("每日投资操作")).toBeNull();
  });

  it("工作流运行中心拥有独立一级入口和面包屑", () => {
    navigationMock.pathname = "/workflows";
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    expect(within(nav).getByRole("link", { name: "工作流" }).getAttribute("aria-current")).toBe("page");
    const breadcrumb = within(screen.getByLabelText("上下文操作栏")).getByLabelText("所在页面");
    expect(within(breadcrumb).getAllByText("工作流")).toHaveLength(2);
  });

  it("策略验证路由归入量化并展开量化入口", () => {
    navigationMock.pathname = "/research/strategy-validation";
    render(<MainShell><div>内容</div></MainShell>);

    const quant = screen.getByRole("button", { name: "量化" });
    expect(quant.getAttribute("data-active")).toBe("true");
    expect(quant.getAttribute("aria-expanded")).toBe("true");
    expect(within(screen.getByLabelText("量化二级导航")).getByRole("link", { name: "策略与实验" }).getAttribute("data-active")).toBe("true");
  });

  it("证券详情路由归入统一证券入口", () => {
    navigationMock.pathname = "/instruments/CN/600000.SS";
    render(<MainShell><div>内容</div></MainShell>);

    expect(screen.getByRole("button", { name: "证券" }).getAttribute("data-active")).toBe("true");
  });

  it("非今日页面按当前职责排序每日恢复入口", () => {
    navigationMock.pathname = "/trading/risk";
    render(<MainShell><div>内容</div></MainShell>);

    const actions = screen.getByLabelText("每日投资操作");
    expect(within(actions).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "风险检查",
      "工作流",
      "数据核验",
      "复盘记录",
    ]);
  });

  it("一级菜单可以折叠和恢复二级入口", () => {
    navigationMock.pathname = "/research/overview";
    render(<MainShell><div>内容</div></MainShell>);

    expect(screen.getByLabelText("研究二级导航")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "收起研究菜单" }));
    expect(screen.queryByLabelText("研究二级导航")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "展开研究菜单" }));
    expect(screen.getByLabelText("研究二级导航")).toBeTruthy();
  });
});
