import { describe, expect, it } from "vitest";

import { legacyRedirectTargets } from "./legacy-redirects";

describe("旧页面重定向目标", () => {
  it("将已合并页面映射到新的工作流中心标签", () => {
    expect(legacyRedirectTargets.markets).toBe("/research?tab=markets");
    expect(legacyRedirectTargets.instruments).toBe("/research?tab=instruments");
    expect(legacyRedirectTargets.watchlists).toBe("/research?tab=watchlists");
    expect(legacyRedirectTargets.news).toBe("/research?tab=news");
    expect(legacyRedirectTargets.strategies).toBe("/research?tab=strategies");
    expect(legacyRedirectTargets.backtests).toBe("/research?tab=backtests");
    expect(legacyRedirectTargets.portfolio).toBe("/trading?tab=portfolio");
    expect(legacyRedirectTargets.orders).toBe("/trading?tab=orders");
    expect(legacyRedirectTargets.risk).toBe("/trading?tab=risk");
    expect(legacyRedirectTargets.performance).toBe("/reviews?tab=performance");
    expect(legacyRedirectTargets.marketData).toBe("/data?tab=quality");
    expect(legacyRedirectTargets.brokers).toBe("/settings?tab=brokers");
    expect(legacyRedirectTargets.system).toBe("/settings?tab=system");
    expect(legacyRedirectTargets.sessions).toBe("/settings?tab=sessions");
  });
});
