import { expect, it } from "vitest";

import { estimateSettlement, tradeEffect, units } from "./settlement";

const book = { balance: 50000, cash: 49000, debt: 20010, credit: 2000,
  broker: { current: true, credit: 80000, unpaid_interest: 10 } };

it("现金与融资混合买入逐笔扣费，借入本金不重复扣减现金", () => {
  const both = tradeEffect(true, "2400", "10.45", 7.41) + tradeEffect(true, "1400", "35.7", 14.76);
  expect(estimateSettlement(book, both, "49980", "0", "", "10")).toMatchObject({
    balance: "24897.83", cash: "23897.83", credit: "30020", debt: "69990", difference: 0,
  });
});

it("卖券还本恢复券商额度，支付已入账利息不重复计负债", () => {
  const sold = tradeEffect(false, "1500", "32.14", 38.33);
  expect(estimateSettlement(book, sold, "0", "15000", "6", "4")).toMatchObject({
    balance:"83165.67", cash:"82165.67", debt:"5004", credit:"95000",
  });
});

it("保留单项手动值，其他字段按实际借还和未付利息联动", () => {
  expect(estimateSettlement(book, 0, "", "1000", "0", "12.34", {cash:"47000",credit:"60000"}))
    .toMatchObject({ balance:"49000", cash:"47000", debt:"19012.34", credit:"60000" });
});

it("唯一一笔未清合约随还本金额更新，多份合约保留实际分配", async () => {
  const { renderHook } = await import("@testing-library/react");
  const { useContracts } = await import("./financing-contracts");
  const item = { contract_id: "c1", symbol: "600000.SH", opened:"2026-10-12", maturity:"2027-03-01",
    principal:"1000", status:"active" as const };
  const { result, rerender } = renderHook(
    ({repay, count}) => useContracts({contracts:Array.from({length:count}, (_, i) =>
      ({...item, contract_id:"c"+i})), unpaid_interest:10}, 0, "4", repay),
    { initialProps: {repay:"250.55", count:1} },
  );
  expect(result.current.fields.unpaid_interest).toBe("6");
  expect(result.current.fields.contracts?.[0].principal).toBe("749.45");
  rerender({repay:"1000", count:1});
  expect(result.current.fields.contracts).toEqual([]);
  rerender({repay:"1000", count:2});
  expect(result.current.fields.contracts?.map(v => v.principal)).toEqual(["1000", "1000"]);
});

it("保留原冻结金额，手改冻结后随余额变化重算可用现金", () => {
  expect(estimateSettlement(book, -units(10000), "", "", "", undefined))
    .toMatchObject({ balance: "40000", cash: "39000", frozen: "1000" });
  expect(estimateSettlement(book, -units(10000), "", "", "", undefined, { frozen: "123.4567" }))
    .toMatchObject({ balance: "40000", cash: "39876.5433", frozen: "123.4567", difference: 0 });
  expect(estimateSettlement(book, -units(10000), "", "", "", undefined, { frozen: "0" }))
    .toMatchObject({ balance: "40000", cash: "40000", frozen: "0" });
});
