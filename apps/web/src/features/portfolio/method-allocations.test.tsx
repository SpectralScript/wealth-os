import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { readMethods, saveMethods, type ActualAccount, type AllocationView } from "@/lib/api/portfolio-opening";

import { MethodAllocations } from "./method-allocations";

vi.mock("@/lib/api/portfolio-opening", () => ({ readMethods: vi.fn(), saveMethods: vi.fn() }));

const view: AllocationView = {
  available: "90", balance: "100", basis: "snapshot", version: 1, changed: true,
  currency: "CNY", recorded_at: null, reason: "",
  items: [{ id: "lot", date: "2026-01-05", symbol: "样本", kind: "lot", quantity: "1", method: "manual" }],
  totals: [{ method: "manual", cash: "0" }, { method: "quant", cash: "0" }, { method: "unassigned", cash: "90" }],
};

function open(canWrite: boolean) {
  vi.mocked(readMethods).mockResolvedValue(view);
  render(<QueryClientProvider client={new QueryClient()}>
    <MethodAllocations token="test" owner="alice" account={{ id: "sample" } as ActualAccount} canWrite={canWrite} />
  </QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: "核对资金与批次" }));
}

it("只读用户可查归属，不能提交变更", async () => {
  open(false);
  await screen.findByText(/账本已有变化/);
  expect(screen.queryByLabelText("归属依据")).toBeNull();
  expect(screen.queryByRole("button", { name: "确认归属并保存新版本" })).toBeNull();
});

it("按可用余额限制分配，提交原账本摘要和完整批次", async () => {
  open(true);
  const cash = await screen.findByLabelText(/主观投资可用现金/);
  fireEvent.change(screen.getByLabelText("归属依据"), { target: { value: "样本" } });
  fireEvent.change(cash, { target: { value: "91" } });
  const save = screen.getByRole("button", { name: "确认归属并保存新版本" });
  expect(save.hasAttribute("disabled")).toBe(true);
  fireEvent.change(cash, { target: { value: "90" } });
  vi.mocked(saveMethods).mockResolvedValue({ ...view, version: 2 });
  fireEvent.click(save);
  await waitFor(() => expect(saveMethods).toHaveBeenCalledWith({ id: "sample" }, "test", {
    version: 1, basis: "snapshot", manual: "90", quant: "0", reason: "样本", assignments: { lot: "manual" },
  }, expect.any(String)));
});
