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

  it("由最终 registry 渲染十个一级入口并移除过渡项", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    finalNavigation.forEach(([key, label]) => {
      const control = within(nav).getByRole("link", { name: label });
      expect(control.getAttribute("data-navigation-key")).toBe(key);
    });
    ["市场", "研究", "证券", "量化", "组合", "风险", "学习", "系统", "工作流"]
      .forEach((label) => expect(within(nav).queryByText(label, { selector: "span" })).toBeNull());
  });

  it("全部一级框架均可由键盘进入且具有可见焦点", () => {
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    const quant = within(nav).getByRole("link", { name: "量化分析" });
    const tasks = within(nav).getByRole("link", { name: "任务管理" });

    [quant, tasks].forEach((item) => {
      expect(item.tabIndex).toBe(0);
      expect(item.getAttribute("class")).toContain("focus-visible:ring-2");
    });
    expect(quant.getAttribute("href")).toBe("/quant");
    expect(tasks.getAttribute("href")).toBe("/tasks");
  });

  it.each(existingNavigationCases)(
    "%s 为一级入口提供当前页语义和面包屑",
    (pathname, label, detail, hasParentLink) => {
      navigationMock.pathname = pathname;
      render(<MainShell><div>内容</div></MainShell>);

      const nav = screen.getByLabelText("一级导航");
      expect(within(nav).getByRole("link", { name: label }).getAttribute("aria-current")).toBe("page");

      const breadcrumb = screen.getByRole("navigation", { name: "所在页面" });
      expect(within(breadcrumb).getByText(detail).getAttribute("aria-current")).toBe("page");
      if (hasParentLink) {
        expect(within(breadcrumb).getByRole("link", { name: label })).toBeTruthy();
      } else {
        expect(within(breadcrumb).queryByRole("link")).toBeNull();
      }
    },
  );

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
    expect(nav.querySelectorAll("[data-navigation-key]")).toHaveLength(10);
    expect(trigger.getAttribute("aria-expanded")).toBe("true");

    fireEvent.keyDown(document, { code: "Escape", key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "侧边栏" })).toBeNull());
    expect(trigger.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(trigger);
  });

  it("全局 AI 抽屉关闭后把焦点归还触发按钮", async () => {
    navigationMock.pathname = "/research/projects";
    render(<MainShell><div>内容</div></MainShell>);

    const trigger = screen.getByRole("button", { name: "打开 AI 助手" });
    trigger.focus();
    fireEvent.click(trigger);

    const drawer = await screen.findByRole("dialog", { name: "AI 助手" });
    expect(within(drawer).getByText("当前范围：投资研究 · 研究项目")).toBeTruthy();
    expect(within(drawer).getByText("未向 AI 发送任何数据")).toBeTruthy();
    fireEvent.click(within(drawer).getByRole("button", { name: "关闭" }));

    await waitFor(() => expect(screen.queryByRole("dialog", { name: "AI 助手" })).toBeNull());
    expect(document.activeElement).toBe(trigger);
  });

  it("量化 canonical 工作区提供一级当前页语义", () => {
    navigationMock.pathname = "/quant/models";
    render(<MainShell><div>内容</div></MainShell>);

    const quant = within(screen.getByLabelText("一级导航"))
      .getByRole("link", { name: "量化分析" });
    expect(quant.getAttribute("data-active")).toBe("true");
    expect(quant.getAttribute("aria-current")).toBe("page");
    expect(screen.getByLabelText("量化分析二级导航")).toBeTruthy();

    const breadcrumb = screen.getByRole("navigation", { name: "所在页面" });
    expect(within(breadcrumb).getByRole("link", { name: "量化分析" })).toBeTruthy();
    expect(within(breadcrumb).getByText("模型评估").getAttribute("aria-current")).toBe("page");
  });

  it("证券详情能力收敛到投资研究而不恢复证券一级项", () => {
    navigationMock.pathname = "/research/instruments/CN/600000.SS";
    render(<MainShell><div>内容</div></MainShell>);

    const nav = screen.getByLabelText("一级导航");
    expect(within(nav).getByRole("link", { name: "投资研究" }).getAttribute("aria-current")).toBe("page");
    expect(within(nav).queryByText("证券", { selector: "span" })).toBeNull();
  });

  it("一级菜单可以折叠和恢复二级入口", () => {
    navigationMock.pathname = "/research/projects";
    render(<MainShell><div>内容</div></MainShell>);

    expect(screen.getByLabelText("投资研究二级导航")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "收起投资研究菜单" }));
    expect(screen.queryByLabelText("投资研究二级导航")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "展开投资研究菜单" }));
    expect(screen.getByLabelText("投资研究二级导航")).toBeTruthy();
  });

  it("非工作台页面按当前职责排序每日恢复入口", () => {
    navigationMock.pathname = "/risk";
    render(<MainShell><div>内容</div></MainShell>);

    const actions = screen.getByLabelText("每日投资操作");
    expect(within(actions).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "风险检查",
      "数据核验",
      "决策复盘",
    ]);
  });
});
