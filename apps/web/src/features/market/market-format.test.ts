import { describe, expect, it } from "vitest";

import { formatMarketRuleValue, formatTradingSession } from "./market-format";

describe("market formatting", () => {
  it("formats market rule objects in stable key order", () => {
    expect(
      formatMarketRuleValue({
        settlement_cycle: "T+1",
        day_trade_allowed: false,
        default_lot_size: 100,
      }),
    ).toBe("day_trade_allowed: false · default_lot_size: 100 · settlement_cycle: T+1");
  });

  it("formats trading session name and time range", () => {
    expect(
      formatTradingSession({
        name: "continuous_am",
        start_time: "09:30:00",
        end_time: "11:30:00",
      }),
    ).toBe("continuous_am 09:30-11:30");
  });
});
