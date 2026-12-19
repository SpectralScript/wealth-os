import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { InstrumentLink } from "./instrument-link";
import { createSecurityDirectory } from "./stock-label";

vi.mock("@/features/auth/session-context", () => ({
  useSession: () => ({ accessToken: "sample", user: { id: "user", roles: [] } }),
}));
vi.mock("./instrument-detail", () => ({
  InstrumentDetail: ({
    marketCode,
    symbol,
    embedded,
  }: {
    marketCode: string;
    symbol: string;
    embedded: boolean;
  }) =>
    embedded ? (
      <p>
        嵌入档案 {marketCode} / {symbol}
      </p>
    ) : null,
}));

it("名称和原始代码打开当前页面的标的详情，关闭后焦点返回证券", async () => {
  const submit = vi.fn();
  render(
    <form onSubmit={submit}>
      <InstrumentLink symbol="600000.SH" name="浦发银行" />
      <InstrumentLink symbol="组合" />
    </form>,
  );
  const trigger = screen.getByRole("button");
  expect(trigger.textContent).toBe("浦发银行 · 600000.SH");
  expect(screen.queryByRole("link")).toBeNull();
  expect(screen.queryByRole("dialog")).toBeNull();
  trigger.focus();
  fireEvent.click(trigger);
  expect(await screen.findByText("嵌入档案 CN / 600000.SH")).toBeTruthy();
  expect(screen.getByRole("dialog", { name: "浦发银行" })).toBeTruthy();
  fireEvent.keyDown(document, { key: "Escape" });
  await waitFor(() => expect(document.activeElement).toBe(trigger));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(submit).not.toHaveBeenCalled();
});

it("详情优先使用本地档案的市场和证券代码，基金沿用受管目录类型", () => {
  const { resolve } = createSecurityDirectory(
    { "600000.SH": "浦发银行", "511010.SH": "国债 ETF" },
    [{ market: "CN_A", exchange: "SSE", symbol: "600000.SS", name: "浦发银行" }],
    ["511010.SH"],
  );
  for (const symbol of ["600000", "SH.600000", "600000.SH"]) {
    expect(resolve(symbol, "CN")).toMatchObject({ market: "CN_A", symbol: "600000.SS" });
  }
  expect(resolve("511010.SS", "CN").target).toEqual({ symbol: "511010.SH", name: "国债 ETF", kind: "fund" });
  expect(resolve("511010.SZ", "CN").target).toBeUndefined();
  expect(resolve("511010", "HK").target).toBeUndefined();
});

it("同一别名对应多份证券档案时保留输入，仅使用精确匹配", () => {
  const { resolve } = createSecurityDirectory({}, [
    { market: "CN", exchange: "SSE", symbol: "600000.SS", name: "浦发银行" },
    { market: "CN_A", exchange: "SSE", symbol: "600000.SH", name: "浦发银行" },
  ]);
  expect(resolve("600000.SS", "CN")).toMatchObject({ market: "CN", symbol: "600000.SS" });
  expect(resolve("600000", "CN")).toMatchObject({ market: "CN", symbol: "600000" });
});
