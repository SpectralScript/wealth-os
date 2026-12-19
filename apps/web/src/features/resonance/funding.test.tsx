import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { confirmStatement, withdrawStatement, recordManualFacts, type BatchDetail } from "@/lib/api/external-facts";
import { FundingDialog } from "./funding";

vi.mock("@/lib/api/external-facts", () => ({ confirmStatement: vi.fn(), withdrawStatement: vi.fn(), recordManualFacts: vi.fn() }));
it("增加本金沿用现有负债和额度，保留冻结现金，复核后才入账", async () => {
  const book = {
    account: "测试",
    portfolio: "p",
    cash: 8500,
    balance: 10000,
    broker: { current: true, date: "2026-01-01", credit: 8000 },
    debt: 1000,
    credit: 4000,
    financing_limit: 5000,
    batch: "prior",
    positions: [],
  };
  const saved = vi.fn();
  const batch = { status: "review", id: "d", warning_count: 0, review_version: 1 } as BatchDetail;
  vi.mocked(recordManualFacts).mockResolvedValue(batch);
  vi.mocked(confirmStatement).mockResolvedValue({ ...batch, status: "confirmed" });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <FundingDialog token="token" book={book} account="a" financing onConfirmed={saved} />
    </QueryClientProvider>,
  );
  fireEvent.click(screen.getByText("资金管理"));
  expect(screen.queryByLabelText("当前融资总负债")).toBeNull();
  for (const [label, value] of [
    ["入金金额", "600.5"],
    ["券商流水编号", "deposit-001"],
    ["到账时间（北京时间）", "13:31:00"],
  ]) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
  fireEvent.click(screen.getByText("核对资金变动"));
  await screen.findByText("确认入账并同步");
  expect(saved).not.toHaveBeenCalled();
  expect(recordManualFacts).toHaveBeenCalledWith(
    "token",
    expect.objectContaining({
      cash_balance: "10600.5",
      available_cash: "9100.5",
      broker: { baseline: "prior", credit: "8000", debt: "1000", sellable: {} },
      entries: [
        expect.objectContaining({ cash_flow_type: "deposit", amount: "600.5", external_id: "deposit-001" }),
      ],
    }),
    expect.any(String),
  );
  vi.mocked(withdrawStatement).mockResolvedValue({ ...batch, status: "blocked" });
  fireEvent.click(screen.getByText("撤回并修改"));
  await screen.findByLabelText("入金金额");
  expect(withdrawStatement).toHaveBeenCalledWith("token", batch);
  expect((screen.getByLabelText("入金金额") as HTMLInputElement).value).toBe("600.5");
  expect(recordManualFacts).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("核对资金变动"));
  fireEvent.click(await screen.findByText("确认入账并同步"));
  await waitFor(() => expect(saved).toHaveBeenCalledTimes(1));
});
