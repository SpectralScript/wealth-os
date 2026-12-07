import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const router = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn() }));
const path = vi.hoisted(() => ({ value: "/home" }));
const mobile = vi.hoisted(() => ({ value: false }));

vi.mock("next/navigation", () => ({ usePathname: () => path.value, useRouter: () => router }));
vi.mock("@/hooks/use-mobile", () => ({ useIsMobile: () => mobile.value }));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ signOut: vi.fn(), user: { display_name: "投资者" } }),
}));

import { MainShell } from "./main-shell";
import { getWorkbenchLocation, searchableWorkbenchGroups, workbenchGroups } from "./workbench-navigation";

const main = () => screen.getByRole("navigation", { name: "主导航" });
const crumbs = () => screen.getByRole("navigation", { name: "所在页面" });
const content = <div>页面内容</div>;

describe("WealthOS 任务导航", () => {
  beforeEach(() => {
    path.value = "/home";
    mobile.value = false;
    router.push.mockClear();
  });

  it("按使用任务呈现工作台和八个分组，仅展开一个分组", () => {
    render(<MainShell>{content}</MainShell>);
    expect(within(main()).getByRole("link", { name: "工作台" }).getAttribute("aria-current")).toBe("page");
    expect(within(main()).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "市场行情", "投资研究", "量化验证", "组合与账本", "风险管理", "决策与复盘", "数据管理", "运行与任务",
    ]);
    const research = within(main()).getByRole("button", { name: "投资研究" });
    const portfolio = within(main()).getByRole("button", { name: "组合与账本" });
    const panel = document.getElementById(research.getAttribute("aria-controls") ?? "");
    expect(panel?.hidden).toBe(true);
    fireEvent.click(research);
    expect(panel?.hidden).toBe(false);
    expect(within(main()).getByRole("link", { name: "策略看板" }).getAttribute("href")).toBe("/quant/strategy-boards");
    fireEvent.click(portfolio);
    expect(research.getAttribute("aria-expanded")).toBe("false");
    expect(within(main()).queryByRole("link", { name: "策略看板" })).toBeNull();
    expect(within(main()).getByRole("link", { name: "券商流水" }).getAttribute("href")).toBe("/decisions/external-facts");
    expect(screen.queryByRole("button", { name: "AI 助手" })).toBeNull();
  });

  it.each([
    ["市场行情", ["/market/overview", "/market/indices", "/market/instruments", "/market/anomalies", "/market/watchlist"]],
    ["投资研究", ["/research/daily", "/research/predictions", "/quant/strategy-boards", "/research/projects", "/quant/routing", "/research/training"]],
    ["量化验证", ["/quant/factors", "/quant/experiments", "/quant/strategies", "/market/validation"]],
    ["组合与账本", ["/portfolio/accounts", "/portfolio/positions", "/decisions/external-facts", "/decisions/reconciliation", "/portfolio/performance"]],
    ["风险管理", ["/risk/exposures", "/risk/simulations", "/risk/exceptions"]],
    ["决策与复盘", ["/decisions/proposals", "/decisions/records", "/reviews/decisions"]],
    ["数据管理", ["/data/assets", "/data/sources"]],
    ["运行与任务", ["/tasks/overview", "/tasks/attention", "/tasks/runs", "/tasks/notifications", "/tasks/search"]],
  ] as const)("%s 展开时直接列出该领域的全部二级页面", (group, hrefs) => {
    render(<MainShell>{content}</MainShell>);
    fireEvent.click(within(main()).getByRole("button", { name: group }));
    const list = within(main()).getByRole("list", { name: group });
    expect(within(list).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(hrefs);
  });

  it.each([
    ["/market/overview", "市场行情", "市场驾驶舱"],
    ["/research/daily", "投资研究", "日常研究"],
    ["/research/predictions", "投资研究", "研究决策中心"],
    ["/quant/experiments", "量化验证", "实验与回测"],
    ["/portfolio/positions", "组合与账本", "真实持仓"],
    ["/decisions/reconciliation", "组合与账本", "账单核对"],
    ["/reviews/decisions", "决策与复盘", "决策复盘"],
    ["/data/assets", "数据管理", "标准数据"],
    ["/tasks/overview", "运行与任务", "运行概览"],
    ["/market/instruments", "市场行情", "股票与ETF"],
    ["/market/anomalies", "市场行情", "异动监测"],
    ["/market/watchlist", "市场行情", "我的自选"],
    ["/market/indices", "市场行情", "板块与指数"],
    ["/market/validation", "量化验证", "市场状态验证"],
    ["/risk/simulations", "风险管理", "风控模拟"],
  ])("打开 %s 时定位当前分组和实际链接", (pathname, group, label) => {
    path.value = pathname;
    render(<MainShell>{content}</MainShell>);
    expect(within(main()).getByRole("button", { name: group }).getAttribute("aria-expanded")).toBe("true");
    expect(within(main()).getByRole("link", { name: label }).getAttribute("aria-current")).toBe("page");
    expect(within(crumbs()).getByText(label).getAttribute("aria-current")).toBe("page");
  });

  it.each([
    ["/research/projects/new", "/research/projects", "新建研究项目"],
    ["/research/evidence", "/research/projects", "研究证据"],
    ["/research/instruments/CN/600000.SS", "/market/instruments", "证券详情"],
    ["/market/indices/industries", "/market/indices", "行业板块"],
    ["/market/indices/themes", "/market/indices", "题材板块"],
    ["/market/indices/clusters", "/market/indices", "聚类板块"],
    ["/market/indices/groups", "/market/indices", "自定义板块"],
    ["/quant/strategy-boards/D1", "/quant/strategy-boards", "SD-01 · 宽基市场超跌修复"],
    ["/quant/factors/compare", "/quant/factors", "因子比较"],
    ["/quant/factors/correlations", "/quant/factors", "因子相关性"],
  ])("子页面 %s 回链所属工作区，保持当前位置准确", (pathname, href, label) => {
    path.value = pathname;
    render(<MainShell>{content}</MainShell>);
    expect(within(crumbs()).getByRole("link").getAttribute("href")).toBe(href);
    expect(within(crumbs()).getByText(label).getAttribute("aria-current")).toBe("page");
    expect(main().querySelector('[aria-current="page"]')).toBeNull();
  });

  it("深链仍识别预留页面，查找结果只收录当前可用入口且无重复", () => {
    const pages = searchableWorkbenchGroups.flatMap((group) => group.pages);
    expect(new Set(pages.map((page) => page.href)).size).toBe(pages.length);
    for (const group of workbenchGroups) {
      const indexed = searchableWorkbenchGroups.find(({ label }) => label === group.label);
      expect(indexed?.pages.map(({ href }) => href)).toEqual(
        expect.arrayContaining(group.pages.map(({ href }) => href)),
      );
    }
    expect(pages.some(({ href }) => href === "/quant/models")).toBe(false);
    expect(pages.some(({ href }) => href === "/research/instruments")).toBe(false);
    expect(pages.some(({ href }) => href === "/market/indices/listings")).toBe(false);
    expect(pages.some(({ href }) => href === "/market/clusters")).toBe(false);
    expect(pages.map(({ href, label }) => [href, label])).toEqual(expect.arrayContaining([
      ["/market/indices/industries", "行业板块"],
      ["/market/indices/themes", "题材板块"], ["/market/indices/groups", "自定义板块"],
      ["/market/indices/clusters", "聚类板块"],
      ["/market/watchlist", "我的自选"],
    ]));
    expect(getWorkbenchLocation("/quant/models")).toMatchObject({ current: "模型评估", group: { key: "quant" } });
  });

  it("移动端通过弹层访问同一分组，Escape 返回触发控件", async () => {
    mobile.value = true;
    render(<MainShell>{content}</MainShell>);
    const trigger = screen.getByRole("button", { name: "切换侧边栏" });
    act(() => trigger.focus());
    fireEvent.click(trigger);
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("button", { name: "组合与账本" })).toBeTruthy();
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("跳过导航时聚焦主要内容", () => {
    render(<MainShell>{content}</MainShell>);
    fireEvent.click(screen.getByRole("link", { name: "跳到主要内容" }));
    expect(document.activeElement?.id).toBe("main-content");
  });
});
