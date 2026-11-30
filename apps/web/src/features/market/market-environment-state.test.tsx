import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketEnvironmentState } from "./market-environment-state";

const rebound: OpenApiSchemas["MarketEnvironmentStateRead"] = {
  market: "M4", long_term: "down", swing: "rebound", sentiment: "repair", risk: "normal",
  reason: "confirmed", matches: ["M4"], missing: [], risk_triggers: [],
  evidence: {
    return60: -0.1, return120: -0.15, return250: -0.2,
    slope5: 0.002, slope20: -0.002, slope60: -0.001,
    r2_20: 0.55, er20: 0.4,
    breadth20: 0.48, breadth60: 0.35, advance_ratio5: 0.59,
    breadth_change5: 0.18, high_low_balance20: -0.02, vr20: 1.15,
    rising_industry_ratio: null, covered_industries: 0, leaders: [],
  },
};

it("保留反弹分类，风险否决时显示依据并保留查看路由的入口", () => {
  const retry = vi.fn();
  const data = { status: "ok", trade_date: "2026-11-27", state: rebound } as const;
  const { rerender } = render(<MarketEnvironmentState data={data} pending={false} error={false} retry={retry} />);
  expect(screen.getByRole("heading", { name: "MKT-04 · 下跌后修复" })).toBeTruthy();
  expect(screen.getAllByRole("link", { name: /策略路由/ })).toHaveLength(2);

  rerender(<MarketEnvironmentState data={{ ...data, state: {
    ...rebound, risk: "veto", risk_triggers: ["drawdown"],
  } }} pending={false} error={false} retry={retry} />);
  expect(screen.getByRole("heading", { name: "MKT-04 · 下跌后修复" })).toBeTruthy();
  expect(screen.getByRole("alert").textContent).toContain("高波动下跌且 60 日回撤触及阈值");
});

it("显示加载、待补齐、冲突与失败各自的反馈", () => {
  const retry = vi.fn();
  const { rerender } = render(<MarketEnvironmentState pending error={false} retry={retry} />);
  expect(screen.getByRole("status")).toBeTruthy();

  rerender(<MarketEnvironmentState data={{ status: "incomplete", state: {
    ...rebound, market: "M0", swing: "unknown", risk: "unknown", reason: "conflict",
    missing: ["risk"], matches: ["M2", "M4"],
  } }} pending={false} error={false} retry={retry} />);
  expect(screen.getByText("同时符合 结构性牛市、下跌后修复")).toBeTruthy();

  rerender(<MarketEnvironmentState pending={false} error retry={retry} />);
  fireEvent.click(screen.getByRole("button", { name: "重试" }));
  expect(retry).toHaveBeenCalledOnce();
});

it("显示震荡子状态、交叉检查和逐条规则，同时关闭高波动震荡的研究路由", () => {
  render(<MarketEnvironmentState data={{ status: "ok", state: {
    ...rebound, market: "M3", swing: "range", range_state: "M3c", cross_check: "divergent",
    checks: { M3: { r2_low: true, ma_crosses: null, sector_rotation: false } },
  } }} pending={false} error={false} retry={vi.fn()} />);
  expect(screen.getByRole("heading", { name: "MKT-03-C · 高波动震荡" })).toBeTruthy();
  expect(screen.getByRole("alert").textContent).toContain("风险复核");
  fireEvent.click(screen.getByText("分类依据"));
  expect(screen.getByText("趋势分歧")).toBeTruthy();
  fireEvent.click(screen.getByText("量化规则核对"));
  expect(screen.getByText("R²20 < 0.40")).toBeTruthy();
  expect(screen.getByText("待核验")).toBeTruthy();
});

it("展示已确认状态与连续收盘候选，并允许风险即时覆盖确认进度", () => {
  const retry = vi.fn();
  const transition: OpenApiSchemas["MarketTransitionRead"] = {
    version: "market-environment-transition/v1", daily: "M1", previous: "M4", candidate: "M1",
    candidate_days: 2, confirmation_days: 3, broad_entry_breadth20: 0.60,
    broad_exit_breadth20: 0.50, reason: "confirming", risk_override: false,
  };
  const state = { ...rebound, transition } satisfies typeof rebound;
  const { rerender } = render(<MarketEnvironmentState data={{ status: "ok", state }}
    pending={false} error={false} retry={retry} />);
  expect(screen.getByRole("heading", { name: "MKT-04 · 下跌后修复" })).toBeTruthy();
  expect(screen.getByText("MKT-01 · 普涨趋势 · 2/3 个收盘日")).toBeTruthy();
  expect(screen.queryByText(/当前环境解读/)).toBeNull();

  rerender(<MarketEnvironmentState data={{ status: "ok", state: {
    ...state, risk: "veto", risk_triggers: ["limit_down"], transition: { ...transition, risk_override: true },
  } }} pending={false} error={false} retry={retry} />);
  expect(screen.getByText("MKT-01 · 普涨趋势 · 2/3 个收盘日")).toBeTruthy();
  expect(screen.getByRole("alert").textContent).toContain("风险否决");
});

it("已确认环境可下钻到收盘证据，风险否决后保留解读但暂停研究", () => {
  const data = { status: "ok", trade_date: "2026-11-27", state: rebound } as const;
  const props = { pending: false, error: false, retry: vi.fn() };
  const { rerender } = render(<MarketEnvironmentState {...props} data={data} />);
  const details = screen.getByText("当前环境解读 · 阶段性修复");
  fireEvent.click(details);
  expect(screen.getByText("48%")).toBeTruthy();
  expect(screen.getByRole("link", { name: "查看策略路由" }).getAttribute("href")).toBe("/quant/routing");

  rerender(<MarketEnvironmentState {...props} data={{
    ...data, state: { ...rebound, risk: "veto" },
  }} />);
  expect(screen.getByRole("alert").textContent).toContain("风险否决");

  rerender(<MarketEnvironmentState {...props} data={{
    ...data, status: "incomplete", state: { ...rebound, market: "M0", reason: "undecided" },
  }} />);
  expect(screen.queryByText(/当前环境解读/)).toBeNull();
});
