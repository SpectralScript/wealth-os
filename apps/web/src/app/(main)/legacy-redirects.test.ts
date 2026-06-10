import { describe, expect, it } from "vitest";

import { getLegacyRedirectTarget, legacyRedirectTargets } from "./legacy-redirects";

describe("旧页面重定向目标", () => {
  it("将已合并页面映射到新的流程中心标签", () => {
    expect(legacyRedirectTargets.markets).toBe("/research/market-rules");
    expect(legacyRedirectTargets.instruments).toBe("/research/instrument-pool");
    expect(legacyRedirectTargets.watchlists).toBe("/research/instrument-pool");
    expect(legacyRedirectTargets.news).toBe("/research/event-radar");
    expect(legacyRedirectTargets.strategies).toBe("/research/strategy-validation");
    expect(legacyRedirectTargets.backtests).toBe("/research/strategy-validation");
    expect(legacyRedirectTargets.portfolio).toBe("/trading/positions");
    expect(legacyRedirectTargets.orders).toBe("/trading/plans");
    expect(legacyRedirectTargets.risk).toBe("/trading/risk");
    expect(legacyRedirectTargets.performance).toBe("/reviews/performance");
    expect(legacyRedirectTargets.marketData).toBe("/data/items");
    expect(legacyRedirectTargets.brokers).toBe("/settings/trading-access");
    expect(legacyRedirectTargets.system).toBe("/settings/system");
    expect(legacyRedirectTargets.sessions).toBe("/settings/account-security");
  });

  it("通过旧入口 key 查询统一的目标页面", () => {
    expect(getLegacyRedirectTarget("markets")).toBe("/research/market-rules");
    expect(getLegacyRedirectTarget("marketData")).toBe("/data/items");
    expect(getLegacyRedirectTarget("sessions")).toBe("/settings/account-security");
  });
});
