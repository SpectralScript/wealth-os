import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { previewFundamentalRepricing, previewResidualReturn, previewTradeExpectancy } from "@/lib/api/trading-edge";

import { TradingEdgeSimulator } from "./trading-edge-simulator";

vi.mock("@/lib/api/trading-edge", () => ({
  previewTradeExpectancy: vi.fn(), previewEarningsValuation: vi.fn(), previewFundamentalRepricing: vi.fn(),
  previewResidualReturn: vi.fn(),
}));

it("产业重估预设重新计算情景价格和参考价隐含盈利", async () => {
  vi.mocked(previewTradeExpectancy).mockResolvedValue({ expected_net_return: "0.0075", break_even_win_rate: "0.3667", payoff_ratio: "2", recovery: [] });
  const calculate = vi.mocked(previewFundamentalRepricing);
  calculate.mockResolvedValueOnce({ price: "125", relative_change: "0.25", implied_eps: "4", implied_eps_growth: "0" });
  calculate.mockResolvedValueOnce({ price: "60", relative_change: "-0.4", implied_eps: "5", implied_eps_growth: "0.25" });
  render(<QueryClientProvider client={new QueryClient()}><TradingEdgeSimulator token="sample" owner="alice" /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: "交易优势演示" }));
  fireEvent.mouseDown(screen.getByRole("tab", { name: "产业重估情景" }), { button: 0, ctrlKey: false });
  expect(await screen.findByText("125.00 元")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "悲观" }));
  expect((screen.getByLabelText("假设未来每股收益（元）") as HTMLInputElement).value).toBe("3");
  expect(calculate).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole("button", { name: "计算" }));
  expect(await screen.findByText("60.00 元")).toBeTruthy();
  expect(screen.getByText("5.00 元")).toBeTruthy();
  expect(calculate).toHaveBeenLastCalledWith("sample", { future_eps: "3", pe: "20", reference_price: "100", current_eps: "4" }, expect.any(AbortSignal));
});

it("个股残差演示分别显示共同因素解释收益和个股残差", async () => {
  vi.mocked(previewTradeExpectancy).mockResolvedValue({ expected_net_return: "0.0075", break_even_win_rate: "0.3667", payoff_ratio: "2", recovery: [] });
  vi.mocked(previewResidualReturn).mockResolvedValue({ common_return: "0.134", residual_return: "0.116" });
  render(<QueryClientProvider client={new QueryClient()}><TradingEdgeSimulator token="sample" owner="alice" /></QueryClientProvider>);
  fireEvent.click(screen.getByRole("button", { name: "交易优势演示" }));
  fireEvent.mouseDown(screen.getByRole("tab", { name: "个股残差收益" }), { button: 0, ctrlKey: false });
  expect(await screen.findByText("+13.40%")).toBeTruthy();
  expect(screen.getByText("+11.60%")).toBeTruthy();
  expect(previewResidualReturn).toHaveBeenCalledWith("sample", { market_percent: "5", industry_percent: "12", stock_percent: "25", market_beta: "1.0", industry_beta: "1.2" }, expect.any(AbortSignal));
});
