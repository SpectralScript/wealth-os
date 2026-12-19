import { act, renderHook } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { hasCreditAccount, useCommissionPreset } from "./commission-preset";

it("信用账户的现金委托也不套用普通账户费率", () => {
  expect(hasCreditAccount({credit:50000}, false, false)).toBe(true);
  expect(hasCreditAccount({debt:300}, false, false)).toBe(true);
  expect(hasCreditAccount({}, true, false)).toBe(true);
  expect(hasCreditAccount({}, false, true)).toBe(true);
  expect(hasCreditAccount({}, false, false)).toBe(false);
});

it("按账户记住普通户选择，不跨账户生效", () => {
  const values = new Map<string, string>();
  vi.stubGlobal("localStorage", { getItem: (key:string) => values.get(key), setItem: (key:string, value:string) => values.set(key,value) });
  try {
    const a = renderHook(() => useCommissionPreset("a", false));
    act(() => a.result.current.toggle());
    expect(renderHook(() => useCommissionPreset("a", false)).result.current.selected).toBe(true);
    expect(renderHook(() => useCommissionPreset("b", false)).result.current.selected).toBe(false);
  } finally { vi.unstubAllGlobals(); }
});

it("默认信用账户，融资或有负债时忽略本地普通户选择", () => {
  const { result, rerender } = renderHook((credit: boolean) => useCommissionPreset("c", credit), { initialProps:false });
  expect(result.current.selected).toBe(false);
  act(() => result.current.toggle());
  expect(result.current.selected).toBe(true);
  rerender(true);
  expect(result.current.selected).toBe(false);
  rerender(false);
  act(() => result.current.toggle());
});

it("预算与标准利息按天试算，不将零天计为一天", async () => {
  const { estimatedInterest, budgetAnnualPercent } = await import("./financing-contracts");
  expect(estimatedInterest("365000", "3", budgetAnnualPercent)).toBe("120.00");
  expect(estimatedInterest("365000", "1", "8.35")).toBe("83.50");
  expect(estimatedInterest("365000", "0", budgetAnnualPercent)).toBe("0.00");
});
