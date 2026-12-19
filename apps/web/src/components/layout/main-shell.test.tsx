import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const router = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn() }));
const path = vi.hoisted(() => ({ value: "/home" }));
const mobile = vi.hoisted(() => ({ value: false }));

vi.mock("next/navigation", () => ({ usePathname: () => path.value, useRouter: () => router }));
vi.mock("@/hooks/use-mobile", () => ({ useIsMobile: () => mobile.value }));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ signOut: vi.fn(), user: { id: "tester", display_name: "投资者" } }),
}));

import { WorkspacePage } from "./workspace-page";
import { MainShell } from "./main-shell";
import { getWorkbenchLocation, searchableWorkbenchGroups, workbenchGroups } from "./workbench-navigation";

const main = () => screen.getByRole("navigation", { name: "主导航" });
const crumbs = () => screen.getByRole("navigation", { name: "所在页面" });
const content = <WorkspacePage title="测试工作区"><div>页面内容</div></WorkspacePage>;

describe("WealthOS 任务导航", () => {
  beforeEach(() => {
    path.value = "/home";
    mobile.value = false;
    router.push.mockClear();
  });

  it("首页直接展示完整工作流，展开一个分组时收起上一组", () => {
    render(<MainShell>{content}</MainShell>);
    expect(within(main()).getByRole("link", { name: "工作台" }).getAttribute("aria-current")).toBe("page");
    expect(within(main()).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "市场行情", "主观研究", "策略中心", "账户与决策", "数据与任务",
    ]);
    expect(within(main()).getByRole("link",{name:"策略运行"}).getAttribute("href")).toBe("/portfolio/resonance?mode=history");
    const research = within(main()).getByRole("button", { name: "主观研究" });
    const portfolio = within(main()).getByRole("button", { name: "账户与决策" });
    const panel = document.getElementById(research.getAttribute("aria-controls") ?? "");
    expect(panel?.hidden).toBe(true);
    fireEvent.click(research);
    expect(panel?.hidden).toBe(false);
    expect(within(main()).getByRole("link", { name: "日常研究" }).getAttribute("href")).toBe("/research/daily");
    fireEvent.click(portfolio);
    expect(research.getAttribute("aria-expanded")).toBe("false");
    expect(within(main()).queryByRole("link", { name: "日常研究" })).toBeNull();
    expect(within(main()).getByRole("link", { name: "流水与对账" }).getAttribute("href")).toBe("/decisions/external-facts");
    expect(screen.queryByRole("button", { name: "AI 助手" })).toBeNull();
  });

  it.each([
    ["市场行情", ["/market/watchlist", "/market/overview", "/market/indices", "/market/instruments", "/market/anomalies"]],
    ["主观研究", ["/research/daily", "/research/projects", "/research/training"]],
    ["策略中心", ["/strategies/catalog", "/strategies/signals", "/strategies/portfolios", "/strategies/validation", "/quant/strategy-boards", "/quant/factors"]],
    ["账户与决策", ["/portfolio/accounts", "/decisions/external-facts", "/portfolio/performance", "/risk/exposures",
      "/decisions/proposals"]],
    ["数据与任务", ["/data/assets", "/tasks/attention", "/tasks/runs", "/data/sources"]],
  ] as const)("%s 只展示二级入口", (group, hrefs) => {
    render(<MainShell>{content}</MainShell>);
    fireEvent.click(within(main()).getByRole("button", { name: group }));
    const list = within(main()).getByRole("list", { name: group });
    expect(within(list).queryByRole("button")).toBeNull();
    expect(within(list).queryByRole("list")).toBeNull();
    expect(within(list).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(hrefs);
  });

  it.each([
    ["/market/overview", "市场行情", "市场驾驶舱"],
    ["/research/daily", "主观研究", "日常研究"],
    ["/research/predictions", "策略中心", "预测研究"],
    ["/quant/experiments", "策略中心", "实验与回测"],
    ["/portfolio/accounts", "账户与决策", "账户与持仓"],
    ["/decisions/external-facts", "账户与决策", "流水与对账"],
    ["/reviews/decisions", "账户与决策", "决策复盘"],
    ["/data/assets", "数据与任务", "标准数据"],
    ["/tasks/overview", "数据与任务", "运行概览"],
    ["/market/instruments", "市场行情", "股票与ETF"],
    ["/market/anomalies", "市场行情", "异动监测"],
    ["/market/watchlist", "市场行情", "我的自选"],
    ["/market/indices", "市场行情", "板块与指数"],
    ["/market/validation", "策略中心", "市场状态验证"],
    ["/risk/simulations", "账户与决策", "风控模拟"],
  ])("打开 %s 时定位当前分组和实际链接", (pathname, group, label) => {
    path.value = pathname;
    render(<MainShell>{content}</MainShell>);
    expect(within(main()).getByRole("button", { name: group }).getAttribute("aria-expanded")).toBe("true");
    const { active, tab } = getWorkbenchLocation(pathname);
    expect(within(main()).getByRole("link", { name: active!.label }).getAttribute("aria-current")).toBe(tab ? "location" : "page");
    if (tab) {
      const navigation = screen.getByRole("navigation", { name: active!.label });
      expect(navigation.previousElementSibling?.hasAttribute("data-workspace-header")).toBe(true);
      expect(within(navigation).getByRole("link", {name:label}).getAttribute("aria-current")).toBe("page");
      expect(within(main()).queryByRole("link", {name:label})).toBeNull();
    }
    expect(within(crumbs()).getByText(label).getAttribute("aria-current")).toBe("page");
  });

  it.each([
    ["/tasks/search", "/tasks/runs", "查找运行"],
    ["/research/predictions/stock-risk", "/research/predictions", "个股下行风险预测"],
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

  it.each([
    ["策略中心", "研究与验证工具", "/quant/strategy-boards", "/quant/routing", "策略路由"],
    ["账户与决策", "决策、复盘与模拟", "/decisions/proposals", "/reviews/decisions", "决策复盘"],
    ["数据与任务", "数据源与运行概览", "/data/sources", "/tasks/overview", "运行概览"],
  ])("%s 内切换标签保留菜单节点和手动收起状态", (group, menu, first, second, label) => {
    path.value = first;
    const view = render(<MainShell>{content}</MainShell>);
    const link = within(main()).getByRole("link", {name:menu});
    path.value = second;
    view.rerender(<MainShell>{content}</MainShell>);
    expect(within(main()).getByRole("link", {name:menu})).toBe(link);
    expect(link.getAttribute("aria-current")).toBe("location");
    const tabs = screen.getByRole("navigation", {name:menu});
    expect(within(tabs).getByRole("link", {name:label}).getAttribute("aria-current")).toBe("page");
    fireEvent.click(within(main()).getByRole("button",{name:group}));
    path.value = first;
    view.rerender(<MainShell>{content}</MainShell>);
    expect(within(main()).getByRole("button",{name:group}).getAttribute("aria-expanded")).toBe("false");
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
      ["/portfolio/resonance?mode=live", "实盘跟踪"],
      ["/portfolio/resonance?mode=history", "历史回放"],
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
    expect(within(dialog).getByRole("button", { name: "账户与决策" })).toBeTruthy();
    fireEvent.keyDown(dialog, { key: "Escape" });
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("跳过导航时聚焦主要内容", () => {
    render(<MainShell>{content}</MainShell>);
    fireEvent.click(screen.getByRole("link", { name: "跳到主要内容" }));
    expect(document.activeElement?.id).toBe("main-content");
  });
});

it("恢复当前用户的视图和常用页面，过滤未登记的地址和账户参数", () => {
  path.value = "/portfolio/accounts";
  const key = "wealthos:workspace:tester";
  const storage = new Map([[key, JSON.stringify({ favorites: ["https://example.org", "/portfolio/accounts?account=1"] })]]);
  vi.stubGlobal("localStorage", {
    getItem: (name: string) => storage.get(name),
    setItem: (name: string, value: string) => storage.set(name, value),
  });
  const shell = render(<MainShell>{content}</MainShell>);
  expect(screen.queryByRole("navigation", { name: "常用页面" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "加入常用页面" }));
  fireEvent.click(screen.getByRole("button", { name: "切换到紧凑视图" }));
  shell.unmount();
  render(<MainShell>{content}</MainShell>);
  const saved = screen.getByRole("navigation", { name: "常用页面" });
  expect(within(saved).getByRole("link").getAttribute("href")).toBe("/portfolio/accounts");
  expect(screen.getByRole("button", { name: "切换到舒适视图" }).getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: "移出常用页面" }));
  expect(screen.queryByRole("navigation", { name: "常用页面" })).toBeNull();
  vi.unstubAllGlobals();
});

it("页面目录只列出可见区块，跳转后聚焦目标标题", async () => {
  path.value = "/home";
  render(<MainShell><h2>运行检查</h2><h2 hidden>隐藏详情</h2></MainShell>);
  const title = screen.getByRole("heading", { name: "运行检查" });
  Object.defineProperty(title, "innerText", { value: "运行检查" });
  Object.defineProperty(title, "getClientRects", { value: () => [new DOMRect()] });
  const scroll = vi.fn();
  title.scrollIntoView = scroll;
  fireEvent.click(screen.getByRole("button", { name: "页面目录" }));
  const outline = screen.getByRole("navigation", { name: "本页区块" });
  expect(within(outline).queryByText("隐藏详情")).toBeNull();
  fireEvent.click(within(outline).getByRole("button", { name: /运行检查/ }));
  await waitFor(() => expect(document.activeElement).toBe(title));
  expect(scroll).toHaveBeenCalledWith({ block: "start" });
});

it("页面查找优先显示最近访问，排除当前页、运行模式与未注册路径", async () => {
  path.value = "/research/daily";
  const shell = render(<MainShell>{content}</MainShell>);
  for (const href of ["/portfolio/resonance", "/unknown", "/market/overview"]) {
    path.value = href;
    shell.rerender(<MainShell>{content}</MainShell>);
  }
  fireEvent.click(screen.getByRole("button", { name: "查找页面" }));
  const dialog = await screen.findByRole("dialog", { name: "查找页面" });
  const recent = within(dialog).getByRole("group", { name: "最近访问" });
  expect(within(recent).getAllByRole("option")).toHaveLength(1);
  fireEvent.click(within(recent).getByText("日常研究"));
  expect(router.push).toHaveBeenLastCalledWith("/research/daily");
  path.value = "/home";
});

it("跨分组查找优先匹配标题，无结果时可以清除并继续输入", async () => {
  path.value = "/home";
  render(<MainShell>{content}</MainShell>);
  fireEvent.click(screen.getByRole("button", { name: "查找页面" }));
  const dialog = within(await screen.findByRole("dialog", { name: "查找页面" }));
  const input = dialog.getByPlaceholderText("搜索页面、策略代码或用途");
  fireEvent.change(input, { target: { value: "研究" } });
  expect(dialog.getAllByRole("option")[0].textContent).toContain("研究项目");
  fireEvent.change(input, { target: { value: "不存在的页面名称" } });
  fireEvent.click(await dialog.findByRole("button", { name: "清除搜索" }));
  expect(document.activeElement).toBe(input);
  expect(dialog.getAllByRole("option")[0].textContent).toContain("工作台");
});
