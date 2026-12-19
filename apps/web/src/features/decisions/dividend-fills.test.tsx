import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { recordManualFacts } from "@/lib/api/external-facts";
import { ManualFactsDialog } from "./manual-fact-form";

vi.mock("@/lib/api/external-facts", () => ({ recordManualFacts: vi.fn(async () => ({ status: "review" })) }));
vi.mock("@/lib/time", () => ({ todayChinaIsoDate: () => "2026-01-05" }));

it("同日股票及基金分笔回填保留代码、数量、价格与账户", async () => {
  const saved = vi.fn();
  render(<QueryClientProvider client={new QueryClient()}>
    <ManualFactsDialog token="test" portfolio="p" account="a" accountName="合成账户" currency="CNY"
      reconciliation={{ cash: 20000, balance: 20000, positions: [] }} onSaved={saved} />
  </QueryClientProvider>);
  fireEvent.click(screen.getByText("手工录入账户流水"));
  fireEvent.click(await screen.findByText("添加一笔"));
  function fill(id: string, value: string) {
    fireEvent.change(document.getElementById("manual-" + id)!, { target: { value } });
  }
  ["600900.SH", "511010.SH"].forEach((code, i) => {
    fill(i+"-external_id", "sample-"+i);
    fill(i+"-symbol", code);
    fill(i+"-time", "09:31");
    fill(i+"-quantity", "100");
    fill(i+"-price", i ? "100.123" : "10");
    fill(i+"-commission", "5");
    expect(document.getElementById("manual-" + i + "-available")).toBeNull();
  });
  fireEvent.click(screen.getByText("保存并核对"));
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  expect(vi.mocked(recordManualFacts).mock.calls[0][1]).toMatchObject({
    account_id:"a", portfolio_id:"p", record_date:"2026-01-05",
    cash_balance:"8977.69", available_cash:"8977.69",
    entries:[{symbol:"600900.SH",quantity:"100",transfer_fee:"0.01"},
      {symbol:"511010.SH",price:"100.123",commission:"5", transfer_fee:"0"}],
  });
});

it("更正只计新旧差额，保留冻结资金，手改后可以恢复资金试算", async () => {
  render(<QueryClientProvider client={new QueryClient()}>
    <ManualFactsDialog token="test" portfolio="p" account="a" accountName="合成账户" currency="CNY"
      reconciliation={{ cash: 8000, balance: 10000, positions: [], debt: 3000, credit: 7000 }}
      prefill={{ symbol: "600900.SH", side: "buy", correction: {
        ref:"ref", day:"2026-01-05", time:"10:01:00", externalId:"t1", quantity:"100", price:"10",
        commission:"5", transferFee:"0.01",
      } }} onSaved={vi.fn()} />
  </QueryClientProvider>);
  fireEvent.click(screen.getByText("手工录入账户流水"));
  const input = (id: string) => document.getElementById(id) as HTMLInputElement;
  expect(input("manual-balance").value).toBe("10000");
  fireEvent.change(input("manual-0-price"), {target:{value:"11"}});
  expect(input("manual-balance").value).toBe("9900");
  expect(input("manual-cash-available").value).toBe("7900");
  fireEvent.change(input("manual-balance"), {target:{value:"9899.99"}});
  expect(input("manual-cash-available").value).toBe("7899.99");
  expect(screen.getByLabelText("现金差额原因")).toBeTruthy();
  fireEvent.change(input("credit"), {target:{value:"6000"}});
  fireEvent.change(input("manual-0-price"), {target:{value:"12"}});
  expect(input("credit").value).toBe("6000");
  expect(input("manual-balance").value).toBe("9899.99");
  fireEvent.click(screen.getByText("恢复资金试算"));
  expect(input("manual-balance").value).toBe("9800");
  expect(input("credit").value).toBe("7000");
  expect(screen.queryByLabelText("现金差额原因")).toBeNull();
});

it.each(["buy", "sell", "balance"] as const)("普通账户的 %s 录入只展示现金和持仓", async (mode) => {
  render(<QueryClientProvider client={new QueryClient()}>
    <ManualFactsDialog token="test" portfolio="p" account="a" accountName="合成账户" currency="CNY"
      feeAccount="ordinary" balancesOnly={mode === "balance"}
      reconciliation={{ cash: 8000, balance: 10000, positions: [], debt: 0, credit: 50000 }}
      prefill={mode === "balance" ? undefined : { symbol: "600900.SH", side: mode }}
      onSaved={vi.fn()} />
  </QueryClientProvider>);
  fireEvent.click(screen.getByText("手工录入账户流水"));
  const dialog = await screen.findByRole("dialog");
  expect(dialog.textContent).not.toMatch(/融资|负债|可融|借入|还款|还本|利息|合约/);
  expect(screen.getByLabelText(mode === "balance" ? "现金余额（元）" : "成交后现金余额（元）")).toBeTruthy();
  expect(screen.getByLabelText("可用现金（元）")).toBeTruthy();
});

it("没有冻结时只显示余额，手填冻结或可用金额双向联动，确认时不改现金总额", async () => {
  vi.mocked(recordManualFacts).mockClear();
  render(<QueryClientProvider client={new QueryClient()}>
    <ManualFactsDialog token="test" portfolio="p" account="a" accountName="合成账户" currency="CNY"
      feeAccount="credit" balancesOnly reconciliation={{ cash: 10000, balance: 10000, positions: [] }}
      onSaved={vi.fn()} />
  </QueryClientProvider>);
  fireEvent.click(screen.getByText("手工录入账户流水"));
  const input = (label: string) => screen.getByLabelText(label + "（元）") as HTMLInputElement;
  const edit = (label: string, value: string) => fireEvent.change(input(label), { target: { value } });
  expect(input("现金余额").value).toBe("10000");
  expect(screen.queryByLabelText("可用现金（元）")).toBeNull();
  expect(screen.queryByLabelText("冻结资金（元）")).toBeNull();
  fireEvent.click(screen.getByText("调整可用现金或冻结资金"));
  edit("冻结资金", "200.01");
  expect(input("可用现金").value).toBe("9799.99");
  edit("可用现金", "8888.88");
  expect(input("冻结资金").value).toBe("1111.12");
  edit("冻结资金", "10001");
  expect(screen.getByText("冻结资金不能超过现金余额。")).toBeTruthy();
  expect((screen.getByText("保存并核对") as HTMLButtonElement).disabled).toBe(true);
  fireEvent.click(screen.getByText("恢复资金试算"));
  expect(screen.queryByLabelText("冻结资金（元）")).toBeNull();
  fireEvent.click(screen.getByText("调整可用现金或冻结资金"));
  edit("冻结资金", "100");
  expect(screen.queryByLabelText("现金差额原因")).toBeNull();
  fireEvent.click(screen.getByText("保存并核对"));
  await waitFor(() => expect(recordManualFacts).toHaveBeenCalledOnce());
  expect(vi.mocked(recordManualFacts).mock.calls[0][1]).toMatchObject({
    cash_balance: "10000", available_cash: "9900",
  });
});
