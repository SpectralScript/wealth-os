import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { inspect, BrokerChecklist } from "./broker-checklist";
it("阻止重复证券、预支卖款和超卖", () => {
  const s = {
    symbol: "000001.SZ",
    quantity: "100",
    side: "sell" as const,
    available: "100",
    status: "待核对",
  };
  const b = { ...s, side: "buy" as const, symbol: "600000.SH", available: "1050" };
  expect(inspect([s, b], "1050")).toBe("");
  expect(inspect([s, s], "100")).toContain("重复");
  expect(inspect([s, b], "1049")).toContain("可用现金");
  expect(inspect([{ ...s, quantity: "101" }], "")).toContain("可卖");
});
it("手动草稿不自动产生入账入口", () => {
  render(
    <BrokerChecklist
      portfolio="p"
      account="a"
      accountName="账户甲"
      currency="CNY"
      token=""
      onSaved={() => {}}
    />,
  );
  expect(screen.queryByText("按券商回单录入实际成交")).toBeNull();
});
