import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { confirmStatement, withdrawStatement, recordManualFacts, type BatchDetail } from "@/lib/api/external-facts";
import { todayChinaIsoDate } from "@/lib/time";
import { QuickFills, filledQuantity } from "./quick-fills";
import type { Signal } from "./model";

vi.mock("@/lib/api/external-facts", () => ({ confirmStatement: vi.fn(), withdrawStatement: vi.fn(), recordManualFacts: vi.fn() }));
const date = todayChinaIsoDate();
const plan: Signal = {
  symbol: "600000.SH",
  name: "测试证券",
  side: "买入",
  qty: 300,
  limit: 12,
  due: date,
  day: "2026-01-01",
  industry: "银行",
  reason: "测试",
  close: 11,
};
const book = {
  account: "测试",
  portfolio: "p",
  balance: 10000,
  cash: 9800,
  positions: [],
  batch: "old",
  as_of: date,
  trades: [{ symbol: "600000", side: "买入", qty: 100, price: 10, fee: 5 }],
};
function mount(first = plan, feeAccount?: "credit" | "ordinary") {
  const saved = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <QuickFills
        feeAccount={feeAccount}
        plans={[first, { ...plan, symbol: "600001.SH", name: "未成交股票" }]}
        book={book}
        account="a"
        token="token"
        label="快捷录入"
        financing={false}
        onConfirmed={saved}
      />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("快捷录入"));
  return saved;
}
it("普通账户仅带入剩余数量，按实际价格和费用试算，确认前不入账", async () => {
  const saved = mount(plan, "ordinary");
  expect(screen.getByRole("dialog").textContent).not.toMatch(/融资|负债|可融|还本|还款|利息/);
  expect(screen.queryByLabelText(/成交后可卖|当前可卖/)).toBeNull();
  const review: BatchDetail = {
    id: "draft", review_version: 3, status: "review", warning_count: 0,
    portfolio_id: "p", account_id: "a", baseline_kind: "external", baseline_id: "old",
    created_at: date + "T10:00:00+08:00", period_start: date, period_end: date,
    source_kind: "manual", source_file_name: "手工成交", source_sha256: "hash", currency: "CNY",
    findings: [], blocking_count: 0, postings: [], row_count: 1,
    rows: [{ record_type: "trade", row_number: 2, record_date: date, source_row_hash: "hash",
      normalized_data: { external_id: "act-1", available_quantity: "300.0000" } }],
  };
  vi.mocked(recordManualFacts).mockResolvedValue(review);
  vi.mocked(confirmStatement).mockResolvedValue({ ...review, status: "confirmed" });
  fireEvent.click(screen.getAllByText("移除未成交")[1]);
  expect((screen.getByLabelText("成交股数") as HTMLInputElement).value).toBe("200");
  expect((screen.getByLabelText("成交价（元）") as HTMLInputElement).value).toBe("");
  for (const [field, value] of [
    ["成交价（元）", "10.01"],
    ["成交时间", "09:31:01"],
    ["券商成交编号", "act-1"],
    ["佣金", "5.01"],
  ]) {
    fireEvent.change(screen.getByLabelText(field), { target: { value } });
  }
  fireEvent.click(screen.getByText("生成入账预览"));
  await screen.findByText("确认入账并同步");
  expect(screen.getByText(/账本可卖 300 股/)).toBeTruthy();
  expect(screen.getByRole("dialog").textContent).not.toMatch(/融资|负债|可融|还本|还款|利息/);
  expect(confirmStatement).not.toHaveBeenCalled();
  expect(vi.mocked(recordManualFacts).mock.calls[0][1].entries[0]).not.toHaveProperty("available_quantity");
  expect(recordManualFacts).toHaveBeenCalledWith(
    "token",
    expect.objectContaining({
      cash_balance: "7992.97",
      available_cash: "7792.97",
      entries: [
        expect.objectContaining({
          quantity: "200",
          price: "10.01",
          commission: "5.01", transfer_fee: "0.02", tax: "0", other_fee: "0",
          traded_at: date + "T09:31:01+08:00",
        }),
      ],
    }),
    expect.any(String),
  );
  vi.mocked(withdrawStatement).mockResolvedValue({ ...review, status: "blocked" });
  fireEvent.click(screen.getByText("撤回并修改"));
  await screen.findByLabelText("券商成交编号");
  expect(withdrawStatement).toHaveBeenCalledWith("token", review);
  expect((screen.getByLabelText("券商成交编号") as HTMLInputElement).value).toBe("act-1");
  fireEvent.click(screen.getByText("生成入账预览"));
  fireEvent.click(await screen.findByText("确认入账并同步"));
  await waitFor(() => expect(saved).toHaveBeenCalledTimes(1));
  expect(confirmStatement).toHaveBeenCalledWith("token", review, expect.objectContaining({ expected_version: 3 }));
});

it("跨日补录按原成交日期扣除同方向已录股数", () => {
  const historical = { ...plan, due: "2026-01-05" };
  const trade = book.trades[0];
  expect(
    filledQuantity(historical, {
      ...book,
      as_of: "2026-01-09",
      trades_by_day: {
        "2026-01-05": [trade, { ...trade, side: "卖出" }, { ...trade, qty: 50 }],
        "2026-01-09": [trade],
      },
    }),
  ).toBe(150);
});

it("同一批现金与融资买卖分别汇总，借还本金不相互抵消", async () => {
  const { financingTotals } = await import("../decisions/trade-funding");
  expect(
    financingTotals([
      { buy: true },
      { buy: true, amount: "100.11" },
      { buy: true, amount: "55.09" },
      { buy: false, amount: "60.05" },
      { buy: false },
    ]),
  ).toEqual({ borrow: "155.2", repay: "60.05" });
});

it("融资买入自动计算整笔本金，修改股数和价格时同步更新，佣金和过户费另扣", async () => {
  mount({ ...plan, funding: "融资买入" });
  fireEvent.click(screen.getAllByText("移除未成交")[1]);
  expect(screen.queryByLabelText("实际借入本金（元）")).toBeNull();
  for (const [field, value] of [
    ["成交价（元）", "10.23"],
    ["成交股数", "100"],
    ["佣金", "5"],
  ]) {
    fireEvent.change(screen.getByLabelText(field), { target: { value } });
  }
  expect(screen.getByLabelText("整笔融资本金（元）").textContent).toBe("1023");
  expect((screen.getByLabelText("期末总负债") as HTMLInputElement).value).toBe("1023");
  expect((screen.getByLabelText("可用现金（元）") as HTMLInputElement).value).toBe("9794.99");
  fireEvent.change(screen.getByLabelText("成交价（元）"), { target: { value: "12.01" } });
  expect(screen.getByLabelText("整笔融资本金（元）").textContent).toBe("1201");
});

it("同股融资先入账，跨批次只预填剩余现金单", async () => {
  const { pendingDrafts } = await import("./quick-fills");
  const signal: Signal = {
    ...plan,
    funding: "分笔买入",
    parts: [
      { funding: "现金买入", qty: 200 },
      { funding: "融资买入", qty: 100 },
    ],
  };
  const recorded = { ...book.trades[0], financing_amount: "1000" };
  const remaining = pendingDrafts(signal, { ...book, as_of: "2099-12-31", trades_by_day: { [date]: [recorded] } });
  expect(remaining).toHaveLength(1);
  expect(remaining[0]).toMatchObject({ qty: "200", amount: undefined });
  const drafts = pendingDrafts(signal, { ...book, trades: [{ ...recorded, financing_amount: "0" }] });
  expect(drafts.map((d) => [d.qty, d.amount])).toEqual([
    ["100", undefined],
    ["100", ""],
  ]);
});

it.each(["买入", "卖出"] as const)("%s可追加成交并自动带入余量，重复成交编号不可提交", (side) => {
  mount({ ...plan, side });
  fireEvent.click(screen.getAllByText("移除未成交")[1]);
  fireEvent.change(screen.getByLabelText("成交股数"), { target: { value: "120" } });
  fireEvent.click(screen.getByText("同股再记一笔"));
  expect(screen.getAllByLabelText("成交股数").map((e) => (e as HTMLInputElement).value)).toEqual(["120", side === "买入" ? "80" : "180"]);
  for (const e of screen.getAllByLabelText("券商成交编号")) fireEvent.change(e, { target: { value: "X01" } });
  expect(screen.getByText(/券商成交编号不能重复/)).toBeTruthy();
  expect((screen.getByText("生成入账预览") as HTMLButtonElement).disabled).toBe(true);
});

it("批量移除只影响未编辑的计划，恢复后保留已录价格和数量", () => {
  mount();
  fireEvent.change(screen.getAllByLabelText("成交价（元）")[0], { target: { value: "10" } });
  fireEvent.change(screen.getAllByLabelText("成交股数")[0], { target: { value: "150" } });
  fireEvent.click(screen.getByRole("button", { name: "移除未填写的 1 笔" }));
  expect(screen.getAllByLabelText("成交股数")).toHaveLength(1);
  expect(screen.getByText("还差 50 股")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "恢复 300 股" }));
  expect(screen.getAllByLabelText("成交股数").map(el => (el as HTMLInputElement).value)).toEqual(["150", "300"]);
  expect((screen.getAllByLabelText("成交价（元）")[0] as HTMLInputElement).value).toBe("10");
});

it("只修改数量的计划仍保留，空白编号不允许核对", () => {
  mount();
  fireEvent.change(screen.getAllByLabelText("成交股数")[1], { target: { value: "50" } });
  fireEvent.click(screen.getByRole("button", { name: "移除未填写的 1 笔" }));
  expect((screen.getByLabelText("成交股数") as HTMLInputElement).value).toBe("50");
  fireEvent.change(screen.getByLabelText("券商成交编号"), { target: { value: "  " } });
  expect(screen.getByText("券商成交编号不能只填空格。")).toBeTruthy();
  expect((screen.getByText("生成入账预览") as HTMLButtonElement).disabled).toBe(true);
});

it("同股两笔买入可独立移除、恢复和追加，保留融资方式", () => {
  mount({
    ...plan,
    funding: "分笔买入",
    parts: [{ funding: "现金买入", qty: 200 }, { funding: "融资买入", qty: 100 }],
  });
  const quantities = () => screen.getAllByLabelText("成交股数").map(el => (el as HTMLInputElement).value);
  expect(quantities()).toEqual(["100", "100", "300"]);
  fireEvent.click(screen.getAllByText("移除未成交")[0]);
  expect(quantities()).toEqual(["100", "300"]);
  fireEvent.click(screen.getByText(/恢复 现金买入/));
  expect(quantities()).toEqual(["100", "300", "100"]);
  fireEvent.change(screen.getAllByLabelText("成交股数")[0], { target: { value: "60" } });
  fireEvent.click(screen.getAllByText("同股再记一笔")[0]);
  expect(quantities()).toEqual(["60", "40", "300", "100"]);
  expect(screen.getAllByLabelText("整笔融资本金（元）")).toHaveLength(2);
});

it("改价保留手填过户费，恢复自动计算后按新的佣金费率试算", () => {
  mount();
  fireEvent.click(screen.getAllByText("移除未成交")[1]);
  const field = (label: string) => screen.getByLabelText(label) as HTMLInputElement;
  const edit = (label: string, value: string) => fireEvent.change(field(label), {target: {value}});
  edit("成交价（元）", "100");
  edit("过户费", "0");
  edit("综合佣金（万分之）", "3");
  edit("成交价（元）", "120");
  expect(field("过户费").value).toBe("0");
  expect(field("佣金").value).toBe("7.2");
  fireEvent.click(screen.getByText("恢复自动计算"));
  expect(field("过户费").value).toBe("0.24");
});

it("普通账户切换涨乐费率时保留本笔增值佣金", () => {
  mount();
  const field = (label: string) => screen.getAllByLabelText(label)[0] as HTMLInputElement;
  fireEvent.change(field("成交价（元）"), {target: {value: "500"}});
  expect(field("佣金").value).toBe("28.54");
  fireEvent.click(screen.getByText("使用涨乐普通账户费率"));
  expect(field("佣金").value).toBe("11.54");
  fireEvent.change(field("增值佣金（万分之）"), {target: {value: "0.2"}});
  expect(field("佣金").value).toBe("13.54");
  fireEvent.click(screen.getByText("改用信用账户费率"));
  expect(field("佣金").value).toBe("30.54");
});

it.each([
  ["credit", "信用账户", "28.54"],
  ["ordinary", "普通账户", "11.54"],
] as const)("按项目固定的 %s 账户估费，保留交割单手改金额", (account, name, commission) => {
  mount(plan, account);
  const field = (label: string) => screen.getAllByLabelText(label)[0] as HTMLInputElement;
  fireEvent.change(field("成交价（元）"), { target: { value: "500" } });
  expect(field("佣金").value).toBe(commission);
  expect(screen.getByText(new RegExp("^" + name + " · "))).toBeTruthy();
  expect(screen.queryByLabelText("账户类型")).toBeNull();
  expect(screen.queryByText(/改用信用账户费率|使用涨乐普通账户费率/)).toBeNull();
  fireEvent.change(field("佣金"), { target: { value: "12.34" } });
  expect(field("佣金").value).toBe("12.34");
});
