import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { getJson, postJson } from "@/lib/api/core";
import { ResonanceWorkspace } from "./workspace";
beforeEach(() => { vi.clearAllMocks(); });

vi.mock("echarts/core", async (original) => ({
  ...(await original<typeof import("echarts/core")>()), init: vi.fn(),
}));
vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ status: "authenticated", accessToken: "token", user: { id: "alice", roles: ["trader"] } }),
}));
vi.mock("@/lib/api/core", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/core")>()),
  getJson: vi.fn(),
  postJson: vi.fn(),
}));
const benchmark = {
  code: "DIV-P12-M",
  name: "现金进攻",
  stock: 1,
  industry: 1,
  annual: 38.3,
  drawdown: 10.82,
  sharpe: 2.007,
  stress: 25.87,
};
const empty = {
  benchmarks: [benchmark, { ...benchmark, code: "DIV-G4-HF", name: "融资集中进攻" }],
  runs: [],
  run: null,
  accounts: [],
};

function mount(mode?: "live" | "history", identity = "") {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ResonanceWorkspace initialMode={mode} initialIdentity={identity} />
    </QueryClientProvider>,
  );
}

it("默认只提供历史回放与实盘跟踪，修改本金不产生模拟账本", async () => {
  vi.mocked(getJson).mockResolvedValue({ capital:200000, coverage:{start:"2014-01-03",end:"2026-12-10"},daily:[],positions:[],orders:[],
  });
  vi.mocked(postJson).mockClear();
  mount();
  expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual(["历史回放", "实盘跟踪"]);
  expect(screen.queryByText("启动模拟运行")).toBeNull();
  const amount = screen.getByLabelText("每策略本金（元）");
  fireEvent.change(amount, { target: { value: "0" } });
  expect(amount.getAttribute("aria-invalid")).toBe("true");
  expect(screen.getByText("请输入大于零的本金，最多保留两位小数。")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "5 万" }));
  expect((amount as HTMLInputElement).value).toBe("50000");
  fireEvent.click(await screen.findByText("重新回放"));
  await waitFor(() => expect(vi.mocked(getJson).mock.calls.at(-1)?.[0]).toContain("capital=50000"));
  expect(postJson).not.toHaveBeenCalled();
});

async function addLive() {
  const add = await screen.findByRole("button", { name: "新增实盘" });
  await waitFor(() => expect(add.hasAttribute("disabled")).toBe(false));
  fireEvent.click(add);
}

it("过期和账本待核对的计划不计入待买卖", async () => {
  const base = { mode: "live", active: true, due: "2026-01-05", count: 1, buys: 1 };
  vi.mocked(getJson)
    .mockResolvedValue({
      ...empty,
      runs: [
        { ...base, strategy: "DIV-P12-M", id: "1", expired: true },
        { ...base, strategy: "DIV-G4-HF", id: "2", error: "存在待确认的券商回填", signal_status: { kind: "review", reason: "请确认券商回填" } },
      ],
    });
  mount("live");
  expect(await screen.findByRole("button", { name: "待卖出 0" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "待买入 0" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "待核对 1" }));
  expect(screen.queryByRole("button", { name: "查看实盘详情 · DIV-P12-M" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "计划已过期 1" }));
  expect(screen.getByRole("button", { name: "查看实盘详情 · DIV-P12-M" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "查看实盘详情 · DIV-G4-HF" })).toBeNull();
});

it("历史回放使用独立只读请求", async () => {
  vi.mocked(getJson)
    .mockImplementation(() => new Promise(() => {}));
  mount("live");
  const header = screen.getByRole("heading", { level: 1 }).closest("[data-workspace-header]");
  expect(header).toBeTruthy();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "历史回放" }), { button: 0 });
  await screen.findByText("回放区间");
  expect(screen.getByRole("heading", { level: 1 }).closest("[data-workspace-header]")).toBe(header);
  expect(screen.getByRole("link", { name: "市场驾驶舱" }).closest("[data-workspace-header]")).toBe(header);
  expect(vi.mocked(getJson).mock.calls.at(-1)?.[0]).toContain(
    "/resonance/dividend-history?strategy=DIV-P12-M&phase=1&capital=200000",
  );
});

function liveFixture(paused = false, adjusted?: number, overrides: Record<string, unknown> = {}) {
  const pos = {
    symbol: "600000.SH",
    name: "样例",
    qty: 500,
    close: 10,
    cost: 9,
    bought: "2026-12-01",
    industry: "测试",
  };
  const run = {
    mode: "live",
    strategy: "DIV-P12-M",
    active: true,
    id: "r1",
    version: 4,
    account_id: "a",
    created: "2026-12-10",
    due: "2026-12-11",
    positions: [pos],
    days:
      adjusted === undefined
        ? []
        : [
            {
              day: "2020-01-02",
              account_id: "a",
              signals: [{ ...pos, side: "卖出", due: "2020-01-03" }],
              execution: adjusted ? [{ ...pos, side: "卖出", due: "2020-01-03", qty: adjusted }] : [],
            },
          ],
    fills: [],
    signals: paused ? [] : [{ ...pos, side: "卖出", reason: "收盘止盈" }],
    sells: paused ? 0 : 1,
    paused,
    actual: {
      account: "测试券商",
      cash: 10000,
      balance: 12000,
      batch: "previous",
      debt: 2000,
      credit: 1000,
      positions: [pos],
      portfolio: "p",
    },
    ...overrides,
  };
  vi.mocked(getJson)
    .mockResolvedValue({ ...empty, benchmarks: overrides.strategy ? [{ ...benchmark, code: run.strategy, name: run.strategy === "DIV-G4-C" ? "长青红利 · 增强" : "长青红利 · 融资均衡" }] : empty.benchmarks, run, runs: [run], accounts: [{ id: "a", name: "测试券商", cash: 10000 }] });
  vi.mocked(postJson).mockResolvedValue({ id: "r1" });
  mount("live", run.id);
}
it("实盘跳过需要注明原因并锁定计划日期和版本", async () => {
  liveFixture();
  fireEvent.click(await screen.findByText("管理策略"));
  fireEvent.click(await screen.findByText("本次跳过"));
  const submit = screen.getByRole("button", { name: "确认本次跳过" }) as HTMLButtonElement;
  expect(submit.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText(/调整原因/), { target: { value: "暂缓成交" } });
  fireEvent.click(submit);
  await waitFor(() =>
    expect(postJson).toHaveBeenCalledWith(
      "/api/v1/resonance/r1/intervene",
      { action: "skip", version: 4, symbol: "600000.SH", reason: "暂缓成交", due: "2026-12-11" },
      "token",
    ),
  );
});
it("可单独复核可卖数量和融资负债，提交空流水并绑定当前账本", async () => {
  liveFixture(true, undefined, { strategy: "DIV-G4-J40", financing_pct: 100 });
  vi.mocked(postJson).mockResolvedValue({ id: "draft", status: "review", rows: [], findings: [], postings: [] });
  fireEvent.click(await screen.findByText("资金与持仓对账"));
  fireEvent.change(screen.getByLabelText(/期末融资总负债/), { target: { value: "2100" } });
  fireEvent.change(screen.getByLabelText(/可卖股数/), { target: { value: "300" } });
  fireEvent.click(screen.getByText("保存并核对"));
  await waitFor(() =>
    expect(postJson).toHaveBeenCalledWith(
      "/api/v1/external-facts/manual",
      expect.objectContaining({
        account_id: "a",
        cash_balance: "12000",
        available_cash: "10000",
        entries: [],
        broker: expect.objectContaining({
          baseline: "previous",
          debt: "2100",
          credit: "1000",
          sellable: { "600000.SH": 300 },
        }),
      }),
      "token",
      expect.anything(),
    ),
  );
  expect(await screen.findByRole("dialog", { name: "核对券商记录" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "返回当前视图" }));
  expect(screen.getByRole("tabpanel", { name: "账户与记账" })).toBeTruthy();
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("批量同步仅提交当前模式并等待账户检查时间更新", async () => {
  const runs = empty.benchmarks.map((b) => ({ strategy: b.code, id: b.code, active: true, mode: "live" }));
  vi.mocked(getJson)
    .mockResolvedValue({ ...empty, runs });
  vi.mocked(postJson).mockResolvedValue(runs.map((r) => r.id));
  mount("live");
  fireEvent.click(await screen.findByRole("button", { name: /同步全部/ }));
  await screen.findByText(/同步中 · 已检查 0\/2/);
  expect(postJson).toHaveBeenCalledWith("/api/v1/resonance/refresh-active?mode=live", {}, "token");
});

it.each([100, 0])("跨日补录沿用调整后的 %i 股，已跳过的不再预填", async (qty) => {
  liveFixture(false, qty);
  fireEvent.mouseDown(await screen.findByRole("tab", { name: "账户与记账" }), { button: 0 });
  await screen.findByText("手动记账");
  if (qty) {
    const summary = screen.getByText(/卖出 0\/100 股/);
    expect(summary.querySelector("button")?.getAttribute("aria-haspopup")).toBe("dialog");
    expect(summary.textContent).toContain("样例 · 600000.SH");
  }
  else expect(screen.queryByText("按计划补录")).toBeNull();
});

it.each(["DIV-P12-M","DIV-P16-M","DIV-G4-C","DIV-G4-HF","DIV-G4-J40"])("%s 使用同一组区间控件、明细标签和单笔交易窗口", async (code) => {
  vi.clearAllMocks();
  const day = "2026-12-10";
  const order = { symbol: "600000.SH" };
  const responses = {
    "DIV-P12-M": {
      capital: 200000, coverage: { start: "2014-01-03", end: day }, positions: [[]],
      daily: [[day, 200000, 1000, 0, 199000, 0, 5, 1]],
      orders: [["2026-12-09", day, order.symbol, 100, 10, 5, "成交"]],
    },
  };
  vi.mocked(getJson).mockResolvedValue({ version: "fixture", ...responses[(code.startsWith("DIV-") ? "DIV-P12-M" : code) as keyof typeof responses] });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ResonanceWorkspace initialStrategy={code} />
    </QueryClientProvider>,
  );
  await screen.findByText("回放收益");
  expect(screen.queryByRole("spinbutton", { name: /融资/ })).toBeNull();
  const capital = screen.getByRole("spinbutton", { name: "每策略本金（元）" });
  fireEvent.change(capital, { target: { value: "123456.78" } });
  fireEvent.click(screen.getByRole("button", { name: "重新回放" }));
  await screen.findByText("回放收益");
  expect(vi.mocked(getJson).mock.calls.some(([url]) => url.includes("capital=123456.78"))).toBe(true);
  for (const name of ["起始日期", "结束日期", "重新回放", "策略对比", "导出历史账本"]) {
    expect(screen.getByRole("button", { name })).toBeTruthy();
  }
  expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual([
    "历史回放", "实盘跟踪", "收益对照", "账户走势", "逐笔委托 · 1", "持仓跟踪", "每日记录 · 1", "逐日复盘", "风险与交易",
  ]);
  fireEvent.mouseDown(screen.getByRole("tab", { name: /逐笔委托/ }), { button: 0 });
  fireEvent.change(screen.getByLabelText("证券名称或代码"), { target: { value: "000001" } });
  expect(screen.queryByRole("button", { name: "交易详情" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "清除筛选" }));
  expect((screen.getByLabelText("证券名称或代码") as HTMLInputElement).value).toBe("");
  fireEvent.change(screen.getByLabelText("证券名称或代码"), { target: { value: "600000" } });
  fireEvent.click(screen.getByRole("button", { name: "交易详情" }));
  const dialog = screen.getByRole("dialog", { name: "交易详情" });
  expect(dialog.textContent).toContain("1,000.00");
  expect(dialog.textContent).toContain("600000.SH");
  expect(postJson).not.toHaveBeenCalled();
});

it.each(["DIV-P12-M","DIV-P16-M"])(
  "%s 实盘默认只填写现金即可空仓启动",
  async (strategy) => {
    vi.clearAllMocks();
    vi.mocked(getJson).mockResolvedValue({
      ...empty,
      benchmarks: [{ ...benchmark, code: strategy }],
    });
    vi.mocked(postJson).mockResolvedValue({ id: "live" });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ResonanceWorkspace initialMode="live" initialStrategy={strategy} />
      </QueryClientProvider>,
    );
    await addLive();
    const launch = await screen.findByRole("button", { name: "确认资金并启动实盘" });
    expect(launch.hasAttribute("disabled")).toBe(true);
    fireEvent.change(screen.getByLabelText("策略起始现金（元）"), { target: { value: "0.01" } });
    fireEvent.click(launch);
    await waitFor(() => expect(postJson).toHaveBeenCalledWith(
      "/api/v1/resonance",
      {
        strategy,
        mode: "live",
        ...(strategy.startsWith("DIV-") ? { phase: 1 } : {}),
        opening: {
          confirmed: true, cash: "0.01", stocks: [],
          ...(strategy === "DIV-G4-J40" ? { credit: "0", debt: "0" } : {}),
        },
      },
      "token",
    ));
  },
);

it.each(["C"])("冻结红利 %s 显示资金边界并保留启动周位", async (suffix) => {
  vi.clearAllMocks();
  const strategy = "DIV-G4-" + suffix;
  vi.mocked(getJson).mockResolvedValue({
    ...empty,
    benchmarks: [{ ...benchmark, code: strategy, stock: 0.22, industry: 0.25 }],
  });
  vi.mocked(postJson).mockResolvedValue({ id: "new" });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ResonanceWorkspace initialMode="live" initialStrategy={strategy} />
    </QueryClientProvider>,
  );
  await addLive();
  const launch = await screen.findByRole("button", { name: "确认资金并启动实盘" });
  const cash = screen.getByLabelText("策略起始现金（元）");
  fireEvent.change(cash, { target: { value: "29999" } });
  expect(launch.hasAttribute("disabled")).toBe(true);
  expect(screen.getByText(/50 万元影子组合/)).toBeTruthy();
  fireEvent.change(cash, { target: { value: "30000" } });
  fireEvent.click(launch);
  await waitFor(() => expect(postJson).toHaveBeenCalledWith(
    "/api/v1/resonance", expect.objectContaining({ strategy, phase: 1, mode: "live" }), "token",
  ));
});

it.each([
  ["09:16", false, "等待当日盘前核验", false],
  ["09:16", true, "已通过当日盘前核验", true],
  ["09:25", true, "请勿沿用过期计划", false],
] as const)("长青红利 %s 盘前检查为 %s 时显示%s", async (time, checked, label, actionable) => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    vi.setSystemTime(new Date(`2026-12-14T${time}:00+08:00`));
    liveFixture(false, undefined, {
      strategy: "DIV-G4-J40",
      phase: 1,
      financing_pct: 100,
      due: "2026-12-14",
      auction_budget: { cash: 321, loan: 456, checked },
    });
    expect(await screen.findByText(new RegExp(label))).toBeTruthy();
    expect(Boolean(screen.queryByRole("button", { name: /复制证券代码/ }))).toBe(actionable);
    if (time === "09:16") expect(screen.getByText(/预留现金 321.*计划融资 456/)).toBeTruthy();
  } finally {
    vi.useRealTimers();
  }
});

it.each([
  ["09:04", false, 0, false],
  ["09:12", true, 0, true],
  ["09:25", true, 100, false],
  ["09:26", true, 500, false],
] as const)("长青红利增强 %s 区分委托核验和真实成交回填", async (time, checked, filled, canCopy) => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    const due = "2026-12-18";
    vi.setSystemTime(new Date(`${due}T${time}:00+08:00`));
    const signal = {
      symbol: "600000.SH", name: "浦发银行", day: "2026-12-17", due, side: "买入",
      qty: 500, limit: 10.3, close: 10, reason: "按红利月榜补足仓位",
    };
    liveFixture(false, undefined, {
      strategy: "DIV-G4-C", phase: 1, due, signals: [signal],
      auction_budget: { cash: 5160, loan: 0, checked },
      actual: {
        account: "测试券商", portfolio: "p", cash: 10000, balance: 10000, positions: [],
        trades_by_day: { [due]: filled ? [
          { symbol: signal.symbol, side: signal.side, qty: filled, price: 10.1, fee: 5 },
        ] : [] },
      },
    });
    await screen.findByRole("tab", { name: "交易计划" });
    expect(Boolean(screen.queryByRole("button", { name: /复制证券代码/ }))).toBe(canCopy);
    expect(screen.getByRole("button", { name: "手动记账" })).toBeTruthy();
    const batch = screen.queryByRole("button", { name: /录入今日成交/ });
    const single = screen.queryByRole("button", { name: "录入买入" });
    if (filled === 100) {
      expect(batch).toBeTruthy();
      fireEvent.click(single!);
      expect((screen.getByLabelText("成交股数") as HTMLInputElement).value).toBe("400");
      expect((screen.getByLabelText("成交价（元）") as HTMLInputElement).value).toBe("");
    } else {
      expect(batch).toBeNull();
      expect(single).toBeNull();
    }
    expect(postJson).not.toHaveBeenCalled();
  } finally {
    vi.useRealTimers();
  }
});

it.each([
  ["DIV-P12-M", "2026-12-18T15:30", false],
  ["DIV-G4-C", "2026-12-19T10:00", false],
  ["DIV-G4-C", "2026-12-18T18:10", true],
] as const)("%s 在 %s 按是否生成后续信号区分正常录入和补录", async (strategy, time, published) => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    vi.setSystemTime(new Date(time + ":00+08:00"));
    const day = "2026-12-17";
    const due = "2026-12-18";
    const signal = {
      symbol: "600000.SH", name: "浦发银行", day, due, side: "买入",
      qty: 500, limit: 10.3, close: 10, reason: "建仓",
    };
    const days = [{ account_id: "a", day, signals: [signal], signal_due: due }];
    if (published) days.push({ account_id: "a", day: due, signals: [], signal_due: "2026-12-21" });
    liveFixture(false, undefined, {
      strategy, days, due: days.at(-1)?.signal_due, signals: days.at(-1)?.signals,
      expired: !published,
    });
    const action = published ? "补录" : "录入";
    const when = time.startsWith(due) ? "今日" : " " + due + " ";
    const batch = await screen.findByRole("button", { name: action + when + "成交（1）" });
    expect(Boolean(screen.queryByRole("button", { name: "录入买入" }))).toBe(!published);
    fireEvent.click(batch);
    expect(Boolean(screen.queryByText("补录 2026-12-18 的成交"))).toBe(published);
    if (!time.startsWith(due)) expect(screen.getByText("正常录入 2026-12-18 的成交")).toBeTruthy();
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    fireEvent.mouseDown(screen.getByRole("tab", { name: "账户与记账" }), { button: 0 });
    expect(screen.getByRole("button", { name: "按计划" + action })).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "每日信号" }), { button: 0 });
    if (published) fireEvent.click(screen.getByText("上一交易日"));
    expect(screen.getByRole("button", { name: "按 2026-12-18 开盘计划" + action })).toBeTruthy();
  } finally {
    vi.useRealTimers();
  }
});

it("部分成交显示剩余数量，保留券商凭据并隐藏重复执行入口", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    vi.setSystemTime(new Date("2026-12-11T09:16:00+08:00"));
    const trade = { trade_ref: "batch:2", symbol: "600000.SH", side: "卖出", qty: 200, price: 10,
      fee: 5, external_id: "A123", traded_at: "2026-12-11T09:15:20+08:00", commission: "5" };
    liveFixture(false, undefined, {
      actual: { account: "测试券商", portfolio: "p", cash: 11995, balance: 11995,
        positions: [{symbol:trade.symbol,qty:300,available:300,cost:9,close:10}],
        as_of:"2026-12-11", trades_by_day: {"2026-12-11":[trade]} },
    });
    expect(await screen.findByText(/同向已成交 200 · 未成交 300/)).toBeTruthy();
    expect(screen.queryByRole("button",{name:/复制证券代码/})).toBeNull();
    fireEvent.mouseDown(screen.getByRole("tab", {name:/已确认成交/}), {button:0});
    fireEvent.change(await screen.findByLabelText("证券名称或代码"), {target: {value: "a123"}});
    fireEvent.click(await screen.findByRole("button",{name:"更正成交"}));
    expect((screen.getByLabelText("券商成交编号") as HTMLInputElement).value).toBe("A123");
    expect((screen.getByLabelText("成交数量") as HTMLInputElement).value).toBe("200");
    expect(screen.queryByText("添加一笔")).toBeNull();
  } finally {
    vi.useRealTimers();
  }
});

it("信号下按执行时间展示分笔卖出，忽略跨日和反向成交，可直接更正指定一笔", async () => {
  const trade = { symbol: "600000", side: "卖出", qty: 100, price: 10.123, fee: 5.51,
    external_id: "A001", trade_ref: "batch:1", traded_at: "2026-12-11T09:32:01+08:00" };
  liveFixture(false, undefined, {
    actual: { account: "测试券商", portfolio: "p", cash: 10000, balance: 10000, positions: [],
      trades_by_day: {
        "2026-12-10": [{ ...trade, external_id: "前日" }],
        "2026-12-11": [
          { ...trade, external_id: "A002", trade_ref: "batch:2", corrected: true, qty: 200,
            traded_at: "2026-12-11T10:03:11+08:00", fee: 6.02 },
          trade, { ...trade, side: "买入", external_id: "反向" },
        ],
      } },
  });
  expect(await screen.findByText("2026-12-11 · 实际成交 2 笔")).toBeTruthy();
  expect(screen.getByText(/同向已成交 300 · 未成交 200/)).toBeTruthy();
  expect(screen.getByText("总费用 11.53 元")).toBeTruthy();
  expect(screen.getByText("费用 6.02 元")).toBeTruthy();
  expect(screen.getByText("已更正")).toBeTruthy();
  expect(screen.getAllByText("成交价 10.123 元")).toHaveLength(2);
  expect(screen.getAllByText(/^成交编号 /).map(e => e.textContent)).toEqual(["成交编号 A001", "成交编号 A002"]);
  fireEvent.click(screen.getAllByRole("button", {name:"更正成交"})[1]);
  expect((await screen.findByLabelText("券商成交编号") as HTMLInputElement).value).toBe("A002");
  expect((screen.getByLabelText("成交数量") as HTMLInputElement).value).toBe("200");
});

it("每日信号按次日实际成交展示现金和融资进度，单笔补录只预填该单余量", async () => {
  const day = "2026-01-05", due = "2026-01-06";
  const plan = { day, due, side: "买入", symbol: "600000.SH", name: "浦发银行", qty: 500,
    funding: "分笔买入", parts: [{ qty: 300, funding: "现金买入" }, { qty: 200, funding: "融资买入" }] };
  const trade = { side: "买入", symbol: "600000", qty: 100, price: 10, fee: 5 };
  liveFixture(false, undefined, {
    strategy: "DIV-G4-J40", financing_pct: 100,
    days: [{ day, account_id: "a", signals: [plan] }, { day: due, account_id: "a", signals: [] }],
    actual: { account: "测试券商", portfolio: "p", cash: 50000, balance: 50000, positions: [],
      trades_by_day: { [due]: [{ ...trade, financing_amount: "0" }, { ...trade, qty: 200, financing_amount: "2000" }] } },
  });
  fireEvent.mouseDown(await screen.findByRole("tab", { name: "每日信号" }), { button: 0 });
  fireEvent.click(screen.getByRole("button", { name: "上一交易日" }));
  expect(screen.getByText("已成交 100 / 300 股")).toBeTruthy();
  expect(screen.getByText("已成交 200 / 200 股")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "补录融资买入" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "补录现金买入" }));
  expect((await screen.findByLabelText("成交股数") as HTMLInputElement).value).toBe("200");
});

it("实盘总览可按账户查找，同时展示同一计划的买卖两侧", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    vi.setSystemTime(new Date("2026-12-18T09:12:00+08:00"));
    const runs = ["DIV-P12-M", "DIV-G4-HF", "DIV-G4-J40", "DIV-P16-M"].map((strategy, i) => ({
      id: String(i), account_id: String(i), strategy, mode: "live", active: true,
      due: "2026-12-18", buys: 2, sells: 1, count: 3,
    }));
    vi.mocked(getJson).mockResolvedValue({
      ...empty,
      benchmarks: runs.map(r => ({ ...benchmark, code: r.strategy })),
      runs,
      accounts: runs.map(r => ({ id: r.id, name: "券商账户" + r.id })),
    });
    mount("live");
    const search = await screen.findByLabelText("策略或账户");
    fireEvent.change(search, { target: { value: "券商账户1" } });
    expect(screen.getByText("卖出 1 只 · 买入 2 只")).toBeTruthy();
    expect(screen.queryByText("券商账户0")).toBeNull();
    fireEvent.change(search, { target: { value: "不存在" } });
    fireEvent.click(screen.getByRole("button", {name:"清除筛选"}));
    expect(screen.getAllByText("卖出 1 只 · 买入 2 只")).toHaveLength(4);
  } finally {
    vi.useRealTimers();
  }
});

it("实盘区分上次成功计算、最近检查和下次预计更新，统一显示北京时间", async () => {
  liveFixture(false, undefined, {
    checked: "2026-12-11T01:09:00Z",
    signal_timing: {
      updated_at: "2026-12-11T01:05:12Z",
      updated_kind: "auction",
      next_at: "2026-12-11T09:12:00+08:00",
      next_kind: "auction",
    },
  });
  const timing = await screen.findByRole("group", { name: "交易信号更新时间（北京时间）" });
  expect(timing.textContent).toContain("2026/12/11 09:05:12");
  expect(timing.textContent).toContain("2026/12/11 09:12:00");
  expect(timing.textContent).toContain("盘前核验");
  expect(timing.textContent).not.toContain("09:09:00");
});

it("暂停时保留信号上次更新并隐藏下次调度", async () => {
  liveFixture(true, undefined, {
    signal_timing: {
      updated_at: "2026-12-10T18:10:03",
      updated_kind: "close",
      next_at: null,
      next_kind: null,
    },
  });
  const timing = await screen.findByRole("group", { name: "交易信号更新时间（北京时间）" });
  expect(timing.textContent).toContain("2026/12/10 18:10:03");
  expect(timing.textContent).toContain("已暂停");
});

it("每日信号可回看原计划，补录后自动处理", async () => {
  liveFixture(false, undefined, {
    capital: 100000,
    opening_flow: 0,
    days: [
      { day: "2026-12-09", issued: [], equity: 101260, basis: { balance: 98200, net_flow: 1000 },
        positions: [{ symbol: "600000.SH", name: "样例", qty: 300, cost: 9.4333, close: 10.2 }],
        signals: [{ symbol: "600000.SH", name: "样例", side: "卖出", qty: 100, due: "2026-12-10" }] },
      { day: "2026-12-10", signals: [] },
    ],
  });
  fireEvent.mouseDown(await screen.findByRole("tab", { name: "每日信号" }), { button: 0 });
  expect(await screen.findByText("无买卖信号")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "有成交" }));
  fireEvent.click(screen.getByText("查看全部日期"));
  fireEvent.click(screen.getByText("上一交易日"));
  fireEvent.click(screen.getByRole("button", { name: "有变化" }));
  fireEvent.click(screen.getByRole("button", { name: "仅看差异" }));
  expect(screen.getByText("此侧没有差异委托")).toBeTruthy();
  expect(screen.getByText("新增")).toBeTruthy();
  expect(screen.getByText(/当时计划 · 买入 0 笔 · 卖出 0 笔/)).toBeTruthy();
  expect(screen.getByText(/重算信号 · 买入 0 笔 · 卖出 1 笔/)).toBeTruthy();
  expect(screen.getByText("补录 2026-12-09 成交")).toBeTruthy();
  expect(screen.queryByText("从这天重算")).toBeNull();
  expect(screen.getByText(/自动重算受影响的账本、收益和信号/)).toBeTruthy();
  fireEvent.click(screen.getByText("收盘账本 · 持仓 1 只"));
  expect(await screen.findByText("成本 9.4333 元")).toBeTruthy();
  expect(screen.getByText("98,200.00")).toBeTruthy();
  expect(screen.getAllByText("+260.00")).toHaveLength(2);
});

it("正常录入后提示等待收盘，不需要手动重算", async () => {
  liveFixture(false, undefined, { awaiting_close: { day: "2026-12-11", posting: "p" } });
  expect(await screen.findByText(/账本已更新，收盘后按实际持仓生成下一次信号/)).toBeTruthy();
  fireEvent.click(screen.getByText("管理策略"));
  expect(screen.queryByRole("button", { name: "重新计算" })).toBeNull();
});

it("重算入口只展示覆盖日期，切回全部后可查看最新收盘", async () => {
  liveFixture(false, undefined, {
    capital: 100000, opening_flow: 0,
    signal_replay: { start: "2026-12-08", end: "2026-12-09", count: 2, recorded: "2026-12-10T18:12:00+08:00" },
    days: [8, 9, 10].map((n) => ({
      day: "2026-12-" + String(n).padStart(2, "0"), equity: 100000 - n,
      signals: [], basis: { net_flow: 0 }, reason: "记录日期 " + n,
    })),
  });
  fireEvent.click(await screen.findByRole("button", { name: "查看重算记录" }));
  expect(await screen.findByText(/第 2 \/ 2 个交易日/)).toBeTruthy();
  expect(screen.getByText("记录日期 9")).toBeTruthy();
  expect(screen.getByText("-1.00")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "上一个" }));
  expect(screen.getByText("记录日期 8")).toBeTruthy();
  fireEvent.mouseDown(screen.getByRole("tab", { name: "交易计划" }), { button: 0 });
  fireEvent.mouseDown(screen.getByRole("tab", { name: "每日信号" }), { button: 0 });
  expect(screen.getByText("记录日期 8")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "全部" }));
  expect(screen.getByText("记录日期 10")).toBeTruthy();
});

it("重算对照区分调整、新增和移除", async () => {
  const plan = { symbol: "600000.SH", name: "样例", side: "买入", due: "2026-12-11", qty: 100, limit: 10 };
  liveFixture(false, undefined, {
    days: [{
      day: "2026-12-10",
      issued: [plan, { ...plan, symbol: "600001.SH" }],
      signals: [{ ...plan, qty: 200 }, { ...plan, symbol: "600002.SH" }],
    }],
  });
  fireEvent.mouseDown(await screen.findByRole("tab", { name: "每日信号" }), { button: 0 });
  for (const label of ["已调整", "调整前", "新增", "已移除"]) {
    expect(screen.getByText(label)).toBeTruthy();
  }
});

it("实盘工作区一次只展示一个视图，账户与记账和信号直接切换", async () => {
  liveFixture();
  expect(await screen.findByRole("tab", { name: "交易计划", selected: true })).toBeTruthy();
  expect(screen.queryByText("运行明细")).toBeNull();
  expect(screen.queryByText("资金与持仓对账")).toBeNull();
  for (const name of ["账户与记账", "每日信号", "已确认成交", "持仓跟踪", "账户走势", "交易计划"]) {
    fireEvent.mouseDown(screen.getByRole("tab", { name: new RegExp(name) }), { button: 0 });
    expect(screen.getByRole("tabpanel", { name: new RegExp(name) })).toBeTruthy();
    if (name === "账户与记账") expect(screen.getByText("资金与持仓对账")).toBeTruthy();
    if (name !== "交易计划") expect(screen.queryByText(/收盘止盈/)).toBeNull();
    if (name !== "账户与记账") expect(screen.queryByText("资金与持仓对账")).toBeNull();
  }
});

it("实盘按执行日核对漏买和部分成交，补录只带入该资金方式差额", async () => {
  const due = "2026-01-06";
  const plan = { day: "2026-01-05", due, side: "买入", symbol: "600000.SH", name: "浦发银行",
    qty: 500, funding: "分笔买入", parts: [{ qty: 300, funding: "现金买入" }, { qty: 200, funding: "融资买入" }] };
  liveFixture(false, undefined, {
    strategy: "DIV-G4-J40", financing_pct: 100,
    days: [
      { day: plan.day, account_id: "a", signals: [plan] },
      { day: due, account_id: "a", signals: [] },
      { day: "2026-01-07", account_id: "a", signals: [] },
    ],
    actual: { account: "测试券商", portfolio: "p", cash: 50000, balance: 50000, positions: [],
      trades_by_day: { [due]: [{ side: "买入", symbol: "600000", qty: 100, price: 10, fee: 5, financing_amount: "0" }] } },
  });
  fireEvent.mouseDown(await screen.findByRole("tab", { name: "每日信号" }), { button: 0 });
  fireEvent.click(screen.getByRole("button", { name: "执行差异" }));
  expect(screen.getByText("2026-01-06 执行差异 · 2 笔")).toBeTruthy();
  expect(screen.getByText("现金买入 · 已录 100 / 计划 300 股")).toBeTruthy();
  expect(screen.getByText("融资买入 · 已录 0 / 计划 200 股")).toBeTruthy();
  expect(screen.getAllByText("下期无同向计划")).toHaveLength(2);
  fireEvent.click(screen.getByRole("button", { name: "补录现金买入" }));
  expect((await screen.findByLabelText("成交股数") as HTMLInputElement).value).toBe("200");
});

it("核验明细按需查看，保留暂停与新增提示，忽略旧记录的无关国债提醒", async () => {
  liveFixture(false, undefined, {
    strategy: "DIV-G4-C",
    phase: 1,
    reason: "月榜 2026-12-04 · 防御系数 80.00% · 开盘竞价前可用 20,000.00 元，买入预留 12,000.00 元（不计卖出回款） · 盘前核验后 2 笔，预留 11,000.00 元，国债 ETF 报价请在券商核对 · 暂停 示例证券（停牌） · 其他核验提醒",
  });
  const guide = await screen.findByRole("button", { name: "计划依据与执行说明" });
  expect(screen.queryByText("国债 ETF 报价请在券商核对")).toBeNull();
  expect(screen.getByText(/暂停 示例证券/)).toBeTruthy();
  expect(screen.getByText("其他核验提醒")).toBeTruthy();
  expect(screen.queryByText("80.00%")).toBeNull();
  fireEvent.click(guide);
  for (const value of ["2026-12-04", "80.00%", "20,000.00 元", "12,000.00 元（不计卖出回款）", "11,000.00 元", "2 笔"]) {
    expect(screen.getByText(value)).toBeTruthy();
  }
  expect(screen.getByText(/买入时可接受的最高价/)).toBeTruthy();
  expect(postJson).not.toHaveBeenCalled();
});

it.each([
  ["买入", "09:16", true],
  ["卖出", "09:16", true],
  ["买入", "10:00", false],
  ["卖出", "10:00", false],
] as const)("国债 ETF %s 在 %s 按有效委托显示核对提示和回填入口", async (side, time, show) => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    const due = "2026-12-14";
    vi.setSystemTime(new Date(`${due}T${time}:00+08:00`));
    const symbol = "511010.SH";
    const pos = { symbol, name: "国债 ETF", qty: 300, available: 300, cost: 100, close: 101.123 };
    const limit = side === "卖出" ? 100.112 : 102.134;
    liveFixture(false, undefined, {
      strategy: "DIV-P16-M", phase: 1, due,
      auction_budget: { cash: 0, loan: 0, checked: true },
      actual: { account: "测试券商", portfolio: "p", cash: 50000, balance: 50000, positions: [pos] },
      signals: [{ ...pos, side, due, limit, qty: 200, reason: "股债调整 · 国债 ETF 已自动核验 · 09:15:00 未停牌 · 跌停 91.011 元 · 涨停 111.235 元" }],
    });
    expect(await screen.findByText("200 份")).toBeTruthy();
    expect(screen.getByText("限价")).toBeTruthy();
    expect(screen.getByText(limit + " 元")).toBeTruthy();
    expect(screen.queryByText("国债 ETF 报价请在券商核对")).toBeNull();
    expect(screen.getByText(/国债 ETF 已自动核验.*跌停 91.011 元.*涨停 111.235 元/)).toBeTruthy();
    if (!show) {
      fireEvent.click(screen.getByRole("button", { name: "录入" + side }));
      expect((await screen.findByLabelText("成交份额") as HTMLInputElement).value).toBe("200");
      expect(screen.getByText(new RegExp("计划 200 份 · 限价 " + limit))).toBeTruthy();
      expect((screen.getByLabelText("成交价（元）") as HTMLInputElement).value).toBe("");
    }
  } finally {
    vi.useRealTimers();
  }
});

it("信用账户运行增强策略时，即使账本带有授信和负债也只提供现金记账", async () => {
  liveFixture(true, undefined, { strategy: "DIV-G4-C", fee_account: "credit" });
  const entry = await screen.findByText("手动记账");
  const excluded = /融资|负债|可融|还款|还本|利息|合约|授信/;
  expect(screen.getByRole("tabpanel", { name: "账户与记账" }).textContent).not.toMatch(excluded);
  fireEvent.click(entry);
  const dialog = await screen.findByRole("dialog");
  expect(dialog.textContent).not.toMatch(excluded);
  expect(dialog.textContent).toContain("信用账户");
  expect(screen.getByLabelText("可用现金（元）")).toBeTruthy();
});

it.each([
  ["waiting", "等待数据更新", "周度配置尚未发布"],
  ["calculating", "自动重算中", "正在按最新账本重算持仓"],
  ["review", "待核对", "请确认券商回填"],
])("实盘详情按实际状态显示%s的原因、检查时间和操作", async (kind, label, reason) => {
  liveFixture(false, undefined, {
    signals: [], error: "旧的错误提示",
    signal_status: { kind, reason, action: kind === "review" ? "ledger" : undefined, started_at: "2026-12-11T01:02:10Z" },
    signal_timing: { next_at: "2026-12-11T01:12:00Z", next_kind: "auction" },
  });
  expect(await screen.findByText(reason)).toBeTruthy();
  expect(screen.getByText(label)).toBeTruthy();
  expect(screen.getByText("预计下次检查")).toBeTruthy();
  expect(screen.getByText("2026/12/11 09:12:00")).toBeTruthy();
  expect(screen.queryByText("旧的错误提示")).toBeNull();
  expect(Boolean(screen.queryByText("2026/12/11 09:02:10"))).toBe(kind === "calculating");
  expect(Boolean(screen.queryByText("核对账户流水"))).toBe(kind === "review");
  expect(screen.queryByText("检查数据源")).toBeNull();
});

it("等待数据和自动重算单独筛选，不计入待核对", async () => {
  const runs = ["waiting", "calculating"].map((kind, i) => ({
    id: String(i), strategy: i ? "DIV-P12-M" : "DIV-G4-HF", mode: "live", active: true,
    error: "旧提示", signal_status: { kind, reason: i ? "正在计算" : "等待行情" },
  }));
  vi.mocked(getJson).mockResolvedValue({ ...empty, runs });
  mount("live");
  expect(await screen.findByRole("button", { name: "待核对 0" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "等待更新 1" }));
  expect(screen.getByText("等待行情")).toBeTruthy();
  expect(screen.queryByText("正在计算")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "重算中 1" }));
  expect(screen.getByText("正在计算")).toBeTruthy();
  expect(screen.queryByText("等待行情")).toBeNull();
});

it("实盘日程按日期查看重试、截止和盘后节点", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    vi.setSystemTime(new Date("2026-12-18T09:12:00+08:00"));
    liveFixture(false, undefined, {
      signal_timing: {
        next_at: "2026-12-18T09:14:00+08:00",
        schedule: [
          { at: "2026-12-18T09:10:00+08:00", kind: "auction" },
          { at: "2026-12-18T09:14:00+08:00", kind: "auction" },
          { at: "2026-12-18T09:15:00+08:00", kind: "auction" },
          { at: "2026-12-18T09:25:00+08:00", kind: "cutoff" },
          { at: "2026-12-21T17:10:00+08:00", kind: "weekly" },
        ],
      },
    });
    fireEvent.click(await screen.findByRole("button", { name: "运行日程" }));
    expect(screen.getByText("下一项")).toBeTruthy();
    expect(screen.getByText("09:15")).toBeTruthy();
    expect(screen.queryByText("09:10")).toBeNull();
    expect(screen.getByText("本次开盘计划截止")).toBeTruthy();
    fireEvent.mouseDown(screen.getByRole("tab", { name: "12/21 周一" }), { button: 0 });
    expect(await screen.findByText("周度配置检查")).toBeTruthy();
    expect(screen.queryByText("本次开盘计划截止")).toBeNull();
  } finally {
    vi.useRealTimers();
  }
});

it("运行日程按计划日读取实际执行时间、跳过原因和缺失记录", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    vi.setSystemTime(new Date("2026-12-18T09:22:00+08:00"));
    liveFixture(true);
    const trigger = await screen.findByRole("button", { name: "运行日程" });
    vi.mocked(getJson).mockResolvedValueOnce({ events: [
      { kind: "auction", at: "2026-12-18T09:10:00+08:00", status: "unknown", result: "没有回执" },
      { kind: "auction", at: "2026-12-18T09:12:00+08:00", started: "2026-12-18T09:12:09+08:00",
        finished: "2026-12-18T09:12:11+08:00", status: "skipped", result: "账户已暂停" },
    ] });
    fireEvent.click(trigger);
    expect(await screen.findByText("账户已暂停")).toBeTruthy();
    expect(screen.getByText("09:12:00")).toBeTruthy();
    expect(screen.getByText("09:12:09")).toBeTruthy();
    expect(screen.getByText("09:12:11")).toBeTruthy();
    expect(screen.getByText("已跳过")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "隐藏缺少记录的节点" }));
    expect(screen.queryByText("没有回执")).toBeNull();
    await waitFor(() => expect(vi.mocked(getJson).mock.calls.some(
      ([path]) => path === "/api/v1/resonance/schedule?identity=r1&day=2026-12-18",
    )).toBe(true));
  } finally {
    vi.useRealTimers();
  }
});

it("还原记录区分任务接收与执行开始，未排期时点可展开", async () => {
  liveFixture(true);
  const trigger = await screen.findByRole("button", { name: "运行日程" });
  vi.mocked(getJson).mockResolvedValueOnce({ events: [
    { kind: "auction", at: "2026-12-18T09:14:00+08:00", status: "unscheduled", result: "旧日程没有此节点", restored: true },
    { kind: "auction", at: "2026-12-18T09:12:00+08:00", received: "2026-12-18T09:13:09+08:00",
      sent: "2026-12-18T09:12:00+08:00", status: "success", result: "已核验", restored: true },
  ] });
  fireEvent.click(trigger);
  expect(await screen.findByText("任务接收")).toBeTruthy();
  expect(screen.getByText("分发到接收用时 69 秒")).toBeTruthy();
  expect(screen.queryByText("旧日程没有此节点")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "查看未排期原因" }));
  expect(screen.getByText("旧日程没有此节点")).toBeTruthy();
});

it.each(["waiting", "calculating", "review"])("项目列表在 %s 时保留原信号和同日成交进度", async (kind) => {
  const order = { symbol: "600000.SH", name: "浦发银行", side: "买入", qty: 500, limit: 10.3 };
  const blocked = kind !== "waiting";
  vi.mocked(getJson).mockResolvedValue({
    ...empty,
    runs: [{
      id: "r1", strategy: "DIV-P12-M", mode: "live", active: true, due: "2026-12-11", expired: true,
      error: blocked ? "账本变动" : undefined,
      signal_status: { kind, reason: "保留本期计划" },
      overview: {
        signals: blocked ? [] : [order], reference_signals: blocked ? [order] : [],
        trades: [{ ...order, qty: 200 }], positions: [], closes: [],
      },
    }],
  });
  mount("live");
  expect(await screen.findByText(/仅供记账参考 · 买入 1 笔/)).toBeTruthy();
  expect(screen.getByText(/已录 200/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /复制证券代码/ })).toBeNull();
});

it.each([200, 500])("账本重算期间保留计划并显示已录入的 %i 股", async (qty) => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    vi.setSystemTime(new Date("2026-12-11T10:30:00+08:00"));
    const plan = {
      symbol: "600000.SH", name: "浦发银行", side: "买入", due: "2026-12-11",
      qty: 500, close: 10, limit: 10.3, reason: "本次建仓计划",
    };
    liveFixture(false, undefined, {
      strategy: "DIV-G4-C", signals: [], error: "账本已变动", expired: true,
      reference_signals: [plan], signal_status: { kind: "calculating", reason: "正在按账本更新" },
      actual: { account: "测试券商", portfolio: "p", cash: 10000, balance: 10000, positions: [],
        trades_by_day: { [plan.due]: [{ ...plan, qty, price: 10, fee: 5 }] } },
    });
    expect(await screen.findByText("本次建仓计划")).toBeTruthy();
    expect(screen.getByText(qty === 500 ? "已录足" : "部分成交")).toBeTruthy();
    expect(Boolean(screen.queryByRole("button", { name: "录入买入" }))).toBe(qty < 500);
    expect(screen.queryByRole("button", { name: /复制证券代码/ })).toBeNull();
  } finally {
    vi.useRealTimers();
  }
});

it.each(["买入", "卖出"])("%s逐笔更正只按借还本金差额重算，保留已确认利息", async side => {
  const buy = side === "买入";
  const trade = { symbol: "600000.SH", name: "浦发银行", side, qty: 100, price: 10, fee: 5,
    trade_ref: "batch:1", external_id: "A001", traded_at: "2026-12-11T09:31:00+08:00",
    financing_amount: buy ? "1000" : "900", commission: "5" };
  liveFixture(false, undefined, {
    strategy: "DIV-G4-J40", financing_pct: 100, fee_account: "credit",
    signals: [{ ...trade, funding: buy ? "融资买入" : undefined, close: 10, due: "2026-12-11" }],
    actual: { account: "测试券商", portfolio: "p", batch: "last", cash: 50000, balance: 50000,
      positions: [], as_of: "2026-12-13", debt: 5002, credit: 10000,
      broker: { current: true, credit: 10000, unpaid_interest: 2 },
      trades_by_day: { "2026-12-11": [trade] } },
  });
  fireEvent.click(await screen.findByRole("button", { name: "更正成交" }));
  expect(screen.getByText("本金变动 0 元 · 预计未付利息 2 元")).toBeTruthy();
  if (buy) {
    fireEvent.change(screen.getByLabelText("成交数量"), { target: { value: "200" } });
    expect(screen.getByText("更正后融资负债 6002.22 元 · 剩余可融额度 9000 元")).toBeTruthy();
  } else {
    const repay = screen.getByLabelText("实际归还本金（元）") as HTMLInputElement;
    expect(repay.value).toBe("900");
    fireEvent.change(repay, { target: { value: "400" } });
    expect(screen.getByText("更正后融资负债 5502.11 元 · 剩余可融额度 9500 元")).toBeTruthy();
  }
  expect((screen.getByLabelText("成交后现金余额（元）") as HTMLInputElement).value).toBe(buy ? "50000" : "50500");
  expect(screen.queryByLabelText("本批已付利息（元）")).toBeNull();
});
