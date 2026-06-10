import { describe, expect, it } from "vitest";

import { formatMarketRuleValue, formatTradingSession } from "./market-format";

describe("市场格式化", () => {
  it("按稳定键顺序格式化市场规则对象", () => {
    expect(
      formatMarketRuleValue({
        settlement_cycle: "T+1",
        day_trade_allowed: false,
        default_lot_size: 100,
      }),
    ).toBe("day_trade_allowed: false · default_lot_size: 100 · settlement_cycle: T+1");
  });

  it("把嵌套市场规则格式化为可读摘要而不是 JSON", () => {
    expect(
      formatMarketRuleValue({
        board_rules: { limit_up: 0.1, limit_down: 0.1 },
        supported_order_types: ["limit", "market"],
      }),
    ).toBe(
      "board_rules: limit_down: 0.1；limit_up: 0.1 · supported_order_types: limit、market",
    );
  });

  it("格式化交易时段名称和时间范围", () => {
    expect(
      formatTradingSession({
        name: "continuous_am",
        start_time: "09:30:00",
        end_time: "11:30:00",
      }),
    ).toBe("continuous_am 09:30-11:30");
  });
});
