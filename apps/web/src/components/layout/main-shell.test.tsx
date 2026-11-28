import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const routerMock = vi.hoisted(() => ({ replace: vi.fn() }));
const navigationMock = vi.hoisted(() => ({ pathname: "/home" }));
const mobileMock = vi.hoisted(() => ({ value: false }));

vi.mock("next/navigation", () => ({
  usePathname: () => navigationMock.pathname,
  useRouter: () => routerMock,
}));

vi.mock("@/hooks/use-mobile", () => ({
  useIsMobile: () => mobileMock.value,
}));

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    signOut: vi.fn(),
    user: { display_name: "投资者", email: "investor@example.com" },
  }),
}));

import { MainShell } from "./main-shell";

const finalNavigation = [
  ["home", "工作台", "existing"],
  ["market", "行情分析", "existing"],
  ["data", "数据管理", "existing"],
  ["research", "投资研究", "existing"],
  ["quant", "量化分析", "existing"],
  ["portfolio", "组合管理", "existing"],
  ["risk", "风险管理", "existing"],
  ["decisions", "投资决策", "existing"],
  ["reviews", "复盘", "existing"],
  ["tasks", "任务管理", "existing"],
  ["settings", "设置", "existing"],
] as const;

const existingNavigationCases = [
  ["/home", "工作台", "工作台", false],
  ["/market/overview", "行情分析", "市场环境", true],
  ["/market/indices", "行情分析", "指数与集合", true],
  ["/market/instruments", "行情分析", "股票与基金", true],
  ["/data/assets", "数据管理", "标准数据", true],
  ["/research/evidence", "投资研究", "证据", true],
  ["/quant/projects", "量化分析", "量化项目", true],
  ["/portfolio/positions", "组合管理", "持仓", true],
  ["/risk/issues", "风险管理", "风险事项", true],
  ["/decisions/proposals", "投资决策", "调整建议", true],
  ["/reviews/decisions", "复盘", "决定复盘", true],
  ["/tasks/runs", "任务管理", "程序运行", true],
  ["/settings/connections", "设置", "连接", true],
] as const;

describe("WealthOS 主应用导航", () => {
  beforeEach(() => {
    navigationMock.pathname = "/home";
    mobileMock.value = false;
    routerMock.replace.mockClear();
  });

  it("由最终 registry 渲染十一个一级入口并移除过渡项", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    finalNavigation.forEach(([key, label]) => {
      const control = key === "home"
        ? within(nav).getByRole("link", { name: label })
        : within(nav).getByRole("button", { name: `展开${label}菜单` });
      expect(control.getAttribute("data-navigation-key")).toBe(key);
    });
    ["市场", "研究", "证券", "量化", "组合", "风险", "学习", "系统", "工作流"]
      .forEach((label) => expect(within(nav).queryByText(label, { selector: "span" })).toBeNull());
  });

  it("容器型一级菜单可由键盘聚焦，但不包含页面 href", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    const quant = within(nav).getByRole("button", { name: "展开量化分析菜单" });
    const tasks = within(nav).getByRole("button", { name: "展开任务管理菜单" });

    [quant, tasks].forEach((item) => {
      expect(item.tabIndex).toBe(0);
      expect(item.getAttribute("class")).toContain("focus-visible:ring-2");
    });
    expect(quant.getAttribute("href")).toBeNull();
    expect(tasks.getAttribute("href")).toBeNull();
  });

  it.each(existingNavigationCases)(
    "%s 为真实页面提供当前页语义和面包屑",
    (pathname, label, detail, hasContainer) => {
      navigationMock.pathname = pathname;
      render(<MainShell><div>内容</div></MainShell>);

      const nav = screen.getByLabelText("一级导航");
      const primaryControl = hasContainer
        ? within(nav).getByRole("button", { name: `收起${label}菜单` })
        : within(nav).getByRole("link", { name: label });
      if (hasContainer) {
        expect(primaryControl.getAttribute("data-active")).toBe("true");
        expect(primaryControl.getAttribute("aria-current")).toBeNull();
      } else {
        expect(primaryControl.getAttribute("aria-current")).toBe("page");
      }

      const breadcrumb = screen.getByRole("navigation", { name: "所在页面" });
      expect(within(breadcrumb).getByText(detail).getAttribute("aria-current")).toBe("page");
      expect(within(breadcrumb).queryByRole("link", { name: detail })).toBeNull();
      if (hasContainer) expect(within(breadcrumb).getByText(label)).toBeTruthy();
    },
  );

  it("次级页面可返回模块首页，并可跳到正文而保留当前视图", () => {
    navigationMock.pathname = "/market/indices";
    render(<MainShell><div>内容</div></MainShell>);
    const breadcrumb = screen.getByRole("navigation", { name: "所在页面" });
    expect(within(breadcrumb).getByRole("link", { name: "行情分析" }).getAttribute("href"))
      .toBe("/market/overview");

    const before = window.location.hash;
    fireEvent.click(screen.getByRole("link", { name: "跳到主要内容" }));
    expect(document.activeElement?.id).toBe("main-content");
    expect(window.location.hash).toBe(before);
  });

  it("一级入口保持稳定 DOM 顺序、键盘焦点和可见焦点样式", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    const controls = Array.from(nav.querySelectorAll<HTMLElement>("[data-navigation-key]"));

    expect(controls.map((control) => control.dataset.navigationKey)).toEqual(
      finalNavigation.map(([key]) => key),
    );
    controls.forEach((control) => {
      expect(control.tabIndex).toBe(0);
      expect(control.getAttribute("class")).toContain("focus-visible:ring-2");
      act(() => control.focus());
      expect(document.activeElement).toBe(control);
    });
  });

  it("支持 Ctrl+B 键盘快捷键折叠和恢复桌面侧栏", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const trigger = document.querySelector<HTMLButtonElement>("[data-sidebar='trigger']");
    expect(trigger).toBeTruthy();
    if (!trigger) throw new Error("缺少侧栏触发器。");
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
    fireEvent.keyDown(window, { key: "b", ctrlKey: true });
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    fireEvent.keyDown(window, { key: "b", ctrlKey: true });
    expect(trigger.getAttribute("aria-expanded")).toBe("true");
  });

  it("移动导航使用 Sheet、保留全部入口并在 Escape 后归还焦点", async () => {
    mobileMock.value = true;
    render(<MainShell><div>内容</div></MainShell>);

    const trigger = screen.getByRole("button", { name: "切换侧边栏" });
    trigger.focus();
    fireEvent.click(trigger);

    const sheet = await screen.findByRole("dialog", { name: "侧边栏" });
    const nav = within(sheet).getByLabelText("一级导航");
    expect(nav.querySelectorAll("[data-navigation-key]")).toHaveLength(finalNavigation.length);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");

    fireEvent.keyDown(document, { code: "Escape", key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "侧边栏" })).toBeNull());
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(trigger);
  });

  it("全局 AI 关闭时只显示状态，退出抽屉归还焦点", async () => {
    navigationMock.pathname = "/research/projects";
    render(<MainShell><div>内容</div></MainShell>);

    const trigger = screen.getByRole("button", { name: "打开 AI 助手" });
    trigger.focus();
    fireEvent.click(trigger);

    const drawer = await screen.findByRole("dialog", { name: "AI 助手" });
    expect(within(drawer).getByText("当前范围：投资研究 · 研究项目")).toBeTruthy();
    expect(within(drawer).getByText("AI 助手尚未启用")).toBeTruthy();
    expect(within(drawer).getByText("未向 AI 发送任何数据")).toBeTruthy();
    expect(within(drawer).queryByRole("textbox")).toBeNull();
    expect(within(drawer).getAllByRole("button")).toHaveLength(1);
    fireEvent.click(within(drawer).getByRole("button", { name: "关闭" }));

    await waitFor(() => expect(screen.queryByRole("dialog", { name: "AI 助手" })).toBeNull());
    expect(document.activeElement).toBe(trigger);
  });

  it("量化 canonical 工作区提供一级当前页语义", () => {
    navigationMock.pathname = "/quant/models";
    render(<MainShell><div>内容</div></MainShell>);

    const quant = within(screen.getByLabelText("一级导航"))
      .getByRole("button", { name: "收起量化分析菜单" });
    expect(quant.getAttribute("data-active")).toBe("true");
    expect(quant.getAttribute("aria-current")).toBeNull();
    expect(screen.getByLabelText("量化分析二级导航")).toBeTruthy();

    const breadcrumb = screen.getByRole("navigation", { name: "所在页面" });
    expect(within(breadcrumb).getByRole("link", { name: "量化分析" }).getAttribute("href"))
      .toBe("/quant/projects");
    expect(within(breadcrumb).getByText("模型评估").getAttribute("aria-current")).toBe("page");
  });

  it("证券详情能力收敛到投资研究而不恢复证券一级项", () => {
    navigationMock.pathname = "/research/instruments/CN/600000.SS";
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    expect(within(nav).getByRole("button", { name: "收起投资研究菜单" }).getAttribute("data-active")).toBe("true");
    expect(within(nav).queryByText("证券", { selector: "span" })).toBeNull();
  });

  it("一级菜单可以折叠和恢复二级入口", () => {
    navigationMock.pathname = "/research/projects";
    render(<MainShell><div>内容</div></MainShell>);

    expect(screen.getByLabelText("投资研究二级导航")).toBeTruthy();
    const container = screen.getByRole("button", { name: "收起投资研究菜单" });
    expect(container.getAttribute("href")).toBeNull();
    fireEvent.click(container);
    expect(screen.queryByLabelText("投资研究二级导航")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "展开投资研究菜单" }));
    expect(screen.getByLabelText("投资研究二级导航")).toBeTruthy();
  });

  it("非工作台页面按当前职责排序每日恢复入口", () => {
    navigationMock.pathname = "/risk/issues";
    render(<MainShell><div>内容</div></MainShell>);

    const actions = screen.getByRole("navigation", { name: "每日关键入口" });
    expect(within(actions).getByRole("link", { name: "风险检查" }).getAttribute("href")).toBe("/risk/exposures");
    expect(within(actions).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "风险检查",
      "数据核验",
      "决策复盘",
    ]);
  });
});
