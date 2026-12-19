import { expect, it } from "vitest";
import { tradeFees, type FeeDraft } from "./trade-fees";

function sale(day: string, draft: FeeDraft = {}) {
  return tradeFees("600000.SH", "CN", day, true, "1000", "40", draft);
}

it("按成交日和方向计算股票税费，分项四舍五入到分", () => {
  expect(sale("2022-04-28").total).toBe(52.22);
  expect(sale("2022-04-29").total).toBe(51.82);
  expect(sale("2023-08-27").total).toBe(51.82);
  expect(sale("2023-08-28").values).toEqual({ commission:"11.42", tax:"20", transfer_fee:"0.4", other_fee:"0" });
  expect(tradeFees("000001", "CN", "2026-01-06", false, "100", "5", {}).total).toBe(5.01);
  expect(tradeFees("000001", "CN", "2026-01-06", false, "100", "", {}).total).toBe(0);
});

it("调整佣金、最低收费和实际费用时保留明确填入的零值", () => {
  expect(sale("2026-01-06", { rate:"1", minimum:"2", transfer_fee:"0", other_fee:"0.02" }).total).toBe(24.02);
  expect(sale("2026-01-06", { commission:"0", tax:"0", transfer_fee:"0" }).total).toBe(0);
});

it("基金卖出不套用股票税费，其他市场和未知代码由用户填写", () => {
  for (const symbol of ["510300.SH", "159915.SZ"]) {
    expect(tradeFees(symbol, "CN", "2026-01-06", true, "100", "10", {}).total).toBe(5);
  }
  expect(tradeFees("600000", "HK", "2026-01-06", true, "100", "10", {}).supported).toBe(false);
  expect(tradeFees("未知", "CN", "2026-01-06", true, "100", "10", {}).supported).toBe(false);
});

it("涨乐普通户按证券类别换算千分费率，增值费率先相加再按分舍入", () => {
  const estimate = (symbol: string, draft: FeeDraft = {}, qty = "10000") =>
    tradeFees(symbol, "CN", "2026-12-17", true, qty, "10", draft, true);
  expect(estimate("600000.SH").values).toMatchObject({commission:"11.54", tax:"50", transfer_fee:"1"});
  expect(estimate("159915.SZ").values).toMatchObject({commission:"10", tax:"0", transfer_fee:"0"});
  expect(estimate("600000.SH", {extra:"0.2"}).values.commission).toBe("13.54");
  expect(estimate("510300.SH", {extra:"0.2"}).values.commission).toBe("12");
  expect(estimate("600000.SH", {}, "100").values.commission).toBe("5");
  expect(estimate("600000.SH", {commission:"0", extra:"0.2"}).values.commission).toBe("0");
});

it("实盘默认按信用账户沪深股票综合佣金估算，基金和北交所保留原预设", () => {
  for (const symbol of ["600000.SH", "002001.SZ", "000001"]) {
    for (const sell of [true, false]) {
      const fees = tradeFees(symbol, "CN", "2026-12-01", sell, "1000", "100", {});
      expect(fees.values).toEqual({commission:"28.54", transfer_fee:"1", tax:sell ? "50" : "0", other_fee:"0"});
    }
  }
  for (const symbol of ["510300.SH", "159915.SZ", "920001.BJ"]) {
    expect(tradeFees(symbol, "CN", "2026-12-01", false, "1000", "100", {}).values.commission).toBe("25");
  }
});

it("两类账户的债券和货币 ETF 场内买卖不收最低佣金，保留券商手动更正", () => {
  for (const ordinary of [true, false]) {
    for (const sell of [true, false]) {
      for (const [symbol, name] of [["511010.SH", ""], ["511990", ""], ["159112.SZ", "科创债 ETF"], ["159001", "货币ETF"]]) {
        const fee = (draft: FeeDraft) => tradeFees(symbol, "CN", "2026-12-01", sell, "100", "100", draft, ordinary, name);
        expect(fee({}).total).toBe(0);
        expect(fee({ commission: "1.50" }).total).toBe(1.5);
        expect(fee({ exempt: false }).total).toBe(5);
      }
    }
  }
});

it("万元成交买入收 5.10 元，卖出收 10.10 元，超上限费率只限制估算", () => {
  const fee = (sell: boolean, draft: FeeDraft) => tradeFees("600000", "CN", "2026-12-01", sell, "1000", "10", draft);
  expect(fee(false, {rate:"3"}).total).toBe(5.10);
  expect(fee(true, {rate:"3"}).total).toBe(10.10);
  expect(fee(true, {rate:"29", extra:"2"}).values.commission).toBe("30");
  expect(fee(true, {commission:"31"}).values.commission).toBe("31");
});

it("策略补录全期采用项目账户费率，实际交割单可覆盖估算", () => {
  const estimate = (ordinary: boolean, draft: FeeDraft = {}) =>
    tradeFees("600066.SH", "CN", "2014-01-03", true, "1500", "32.14", draft, ordinary, "宇通客车", true);
  expect(estimate(false).values).toEqual({commission:"13.76", tax:"24.11", transfer_fee:"0.48", other_fee:"0"});
  expect(estimate(true).values.commission).toBe("5.56");
  expect(estimate(false, { tax:"24.10", transfer_fee:"0.47" }).total).toBe(38.33);
});
