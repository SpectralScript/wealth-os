import { describe, expect, it } from "vitest";

import { createStockLabel } from "./stock-label";

describe("股票名称与代码", () => {
  it("沪深代码可使用简称、市场前缀和交易所别名，展示保留原始格式", () => {
    const label = createStockLabel({ "600000.SH": { name: "浦发银行" }, "000001.SZ": { name: "平安银行" } });
    for (const code of ["600000", "600000.SH", "600000.SS", "SH.600000", "sh600000", "600000.XSHG"]) {
      expect(label(code)).toBe(`浦发银行 · ${code}`);
    }
    expect(label("000001.SZ", "历史简称")).toBe("历史简称 · 000001.SZ");
    expect(label("000001.SZ", "000001")).toBe("平安银行 · 000001.SZ");
    expect(label("000001.SZ", null, "CN", "name")).toBe("平安银行");
    expect(label("000001.SH")).toBe("000001.SH");
    expect(label("600000", undefined, "US")).toBe("600000");
  });

  it("同码跨市场不猜测名称，显式市场优先，未知代码按原样显示", () => {
    const label = createStockLabel({ "600000.SH": { name: "600000.SH" } }, [
      { market: "HK", exchange: "HKEX", symbol: "00001", name: "港股样本" },
      { market: "US", exchange: "NASDAQ", symbol: "ABC", name: "美股样本" },
      { market: "CA", exchange: "TSX", symbol: "ABC", name: "加拿大样本" },
    ]);
    expect(label("ABC")).toBe("ABC");
    expect(label("ABC", undefined, "CA")).toBe("加拿大样本 · ABC");
    expect(label("US.ABC", undefined, "CA")).toBe("US.ABC");
    expect(label("US.ABC")).toBe("美股样本 · US.ABC");
    expect(label("HK.00001")).toBe("港股样本 · HK.00001");
    expect(label("600000.SH")).toBe("600000.SH");
    expect(label("未知")).toBe("未知");
  });
});

it("历史股票和基金可补全简称，保留交易所别名和记录中的历史名称", () => {
  const label = createStockLabel({ "511010.SH": "国债 ETF", "600001.SH": "退市样本" });
  expect(label("511010.SS", "511010", "CN")).toBe("国债 ETF · 511010.SS");
  expect(label("511010", "511010.SH", "CN_A")).toBe("国债 ETF · 511010");
  expect(label("600001.SH", "600001.SH", "CN")).toBe("退市样本 · 600001.SH");
  expect(label("600001.SH", "曾用名", "CN")).toBe("曾用名 · 600001.SH");
  expect(label("511010.SZ", null, "CN")).toBe("511010.SZ");
});
