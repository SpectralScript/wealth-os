import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { getJson, postJson } from "@/lib/api/core";
import { dividendCodes } from "./model";
import { ResonanceWorkspace } from "./workspace";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({
    status: "authenticated",
    accessToken: "test",
    user: { id: "alice", roles: ["trader"] },
  }),
}));
vi.mock("@/lib/api/core", async (original) => ({
  ...(await original<typeof import("@/lib/api/core")>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}));

function open(mode: "history" | "live", code: string) {
  vi.clearAllMocks();
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ResonanceWorkspace initialMode={mode} initialStrategy={code} />
    </QueryClientProvider>,
  );
}

it.each(["DIV-G4-B6", "N4", "F稳", "DDR-M", "DDR-M-R1", "DDR-M-A1"])("旧链接 %s 不能触发下架回放", async (code) => {
  vi.mocked(getJson).mockImplementation(() => new Promise(() => {}));
  open("history", code);
  await waitFor(() => expect(getJson).toHaveBeenCalled());
  expect(screen.getByText("原策略已下架")).toBeTruthy();
  expect(screen.queryByLabelText("策略系列")).toBeNull();
  for (const [url] of vi.mocked(getJson).mock.calls)
    expect(url).toContain("/dividend-history?strategy=DIV-P12-M");
  expect(postJson).not.toHaveBeenCalled();
});

it("实盘选择器只提供上架版本，旧缓存不能恢复已下架的入口", async () => {
  vi.mocked(getJson).mockResolvedValue({
    benchmarks: [...dividendCodes, "DIV-G4-B6", "DDR-M-R1", "N4"].map((code) => ({ code, name: code })),
    accounts: [],
    runs: [],
    run: null,
  });
  open("live", "DDR-M-R1");
  fireEvent.click(await screen.findByRole("button", { name: "新增实盘" }));
  const select = await screen.findByLabelText("策略");
  expect(screen.getByText("原策略已下架")).toBeTruthy();
  expect(screen.queryByLabelText("策略系列")).toBeNull();
  fireEvent.keyDown(select, { key: "ArrowDown" });
  const items = await screen.findAllByRole("option");
  expect(items.map((o) => o.textContent?.split(" · ")[0])).toEqual(dividendCodes);
  expect(postJson).not.toHaveBeenCalled();
});

it("历史选择与实盘列表独立，单个实盘需主动打开，新增排除已跟踪策略", async () => {
  const run = {
    id: "one",
    active: true,
    strategy: "DIV-G4-C",
    phase: 3,
    mode: "live",
    account_id: "a",
    created: "2026-12-10",
    positions: [],
    days: [],
    fills: [],
    signals: [],
  };
  vi.mocked(getJson).mockImplementation(async (url) => {
    if (url.includes("dividend-history")) return new Promise(() => {});
    return {
      benchmarks: ["DIV-P12-M", "DIV-P16-M", "DIV-G4-C"].map((code) => ({ code, name: code })),
      accounts: [{ id: "a", name: "示例账户" }],
      runs: [run],
      run,
    };
  });
  open("history", "DIV-P16-M");
  const switchTo = (name: string) => fireEvent.mouseDown(screen.getByRole("tab", { name }), { button: 0 });
  switchTo("实盘跟踪");
  expect(await screen.findByText("示例账户")).toBeTruthy();
  expect(screen.queryByRole("tab", { name: "交易计划" })).toBeNull();
  expect(screen.queryByLabelText("策略")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查看实盘详情 · DIV-G4-C" }));
  await screen.findByRole("tab", { name: "交易计划" });
  fireEvent.click(screen.getByRole("button", { name: "返回实盘列表" }));
  const add = await screen.findByRole("button", { name: "新增实盘" });
  await waitFor(() => expect(add.hasAttribute("disabled")).toBe(false));
  fireEvent.click(add);
  expect(screen.getByRole("dialog", { name: "新增实盘" })).toBeTruthy();
  expect(screen.getByText("示例账户")).toBeTruthy();
  const field = await screen.findByLabelText("策略");
  expect(field.textContent).toContain("DIV-P12-M");
  expect(screen.getByText(/第 1 调仓周/)).toBeTruthy();
  fireEvent.keyDown(field, { key: "ArrowDown" });
  expect((await screen.findAllByRole("option")).map((o) => o.textContent?.split(" · ")[0])).toEqual([
    "DIV-P12-M",
    "DIV-P16-M",
  ]);
  fireEvent.keyDown(screen.getByRole("listbox"), { key: "Escape" });
  fireEvent.click(await screen.findByRole("button", { name: "取消" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByText("示例账户")).toBeTruthy();
  switchTo("历史回放");
  await waitFor(() => expect(vi.mocked(getJson).mock.calls.at(-1)?.[0]).toContain("strategy=DIV-P16-M"));
  expect(postJson).not.toHaveBeenCalled();
});

it("新增实盘提交失败保留弹窗与输入，重试成功后打开新项目", async () => {
  const run = {
    id: "created",
    active: true,
    strategy: "DIV-P12-M",
    mode: "live",
    created: "2026-12-10",
    positions: [],
    days: [],
    signals: [],
    fills: [],
  };
  vi.mocked(getJson).mockImplementation(async (url) => ({
    benchmarks: [{ code: run.strategy, name: "均衡" }],
    accounts: [],
    runs: url.includes("identity=created") ? [run] : [],
    run: url.includes("identity=created") ? run : null,
  }));
  vi.mocked(postJson).mockRejectedValueOnce(new Error("示例启动失败")).mockResolvedValueOnce({ id: run.id });
  open("live", "");
  fireEvent.click(await screen.findByRole("button", { name: "新增实盘" }));
  const cash = screen.getByLabelText("策略起始现金（元）") as HTMLInputElement;
  fireEvent.change(cash, { target: { value: "50000" } });
  const start = screen.getByRole("button", { name: "确认资金并启动实盘" });
  fireEvent.click(start);
  expect(await screen.findByText("示例启动失败")).toBeTruthy();
  expect(cash.value).toBe("50000");
  fireEvent.click(start);
  await screen.findByRole("tab", { name: "交易计划" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(postJson).toHaveBeenCalledTimes(2);
});

it("实盘项目按净入金复合收益，区分最新持仓和分笔成交，截止后只核对", async () => {
  const signal = {
    symbol: "600000.SH",
    name: "浦发银行",
    qty: 500,
    side: "买入",
    limit: 10,
    funding: "分笔买入",
    parts: [
      { qty: 300, funding: "现金买入" },
      { qty: 200, funding: "融资买入" },
    ],
  };
  const run = {
    id: "test",
    strategy: "DIV-G4-J40",
    active: true,
    capital: 10000,
    due: "2026-12-18",
    buys: 1,
    sells: 0,
    count: 1,
    holdings: 1,
    expired: true,
    overview: {
      opening_flow: 3000,
      closes: [
        ["2026-12-16", 11000, 3000],
        ["2026-12-17", 14800, 7900],
      ],
      positions: [{ symbol: "600000.SH", name: "浦发银行", qty: 100 }],
      cash: 12600,
      debt: 1000,
      signals: [signal],
      trades: [{ symbol: "600000.SH", side: "买入", qty: 100, financing_amount: "1000" }],
    },
  };
  vi.mocked(getJson).mockResolvedValue({ benchmarks: [{ code: run.strategy }], runs: [run], accounts: [] });
  open("live", "");
  const chart = await screen.findByRole("img", { name: /累计收益率，2 期/ });
  expect(chart.getAttribute("aria-label")).toContain("-1.00%");
  expect(screen.getByText("-100.00")).toBeTruthy();
  expect(screen.getByText("12,600.00")).toBeTruthy();
  expect(screen.getByText("融资买入")).toBeTruthy();
  expect(screen.getByText("现金买入")).toBeTruthy();
  expect(screen.getByText("已录 100 /").parentElement?.textContent).toContain("200 股");
  expect(screen.getByText(/已过期/)).toBeTruthy();
  expect(screen.getAllByTitle("查看标的详情")).toHaveLength(3);
  expect(postJson).not.toHaveBeenCalled();
});

it.each(["DIV-G4-HF", "DIV-G4-J40"])("从普通账户改选融资策略 %s 时锁定信用账户", async (strategy) => {
  vi.mocked(getJson).mockResolvedValue({
    benchmarks: ["DIV-G4-C", strategy].map(code => ({ code, name: code })),
    accounts: [], runs: [], run: null,
  });
  open("live", "DIV-G4-C");
  fireEvent.click(await screen.findByRole("button", { name: "新增实盘" }));
  const account = () => screen.getByLabelText("账户类型") as HTMLButtonElement;
  fireEvent.keyDown(account(), { key: "ArrowDown" });
  fireEvent.click(await screen.findByRole("option", { name: /普通账户/ }));
  expect(account().textContent).toContain("普通账户");
  fireEvent.keyDown(screen.getByLabelText("策略"), { key: "ArrowDown" });
  fireEvent.click(await screen.findByRole("option", { name: new RegExp(strategy) }));
  expect(account().textContent).toContain("信用账户");
  expect(account().disabled).toBe(true);
  expect(postJson).not.toHaveBeenCalled();
});
