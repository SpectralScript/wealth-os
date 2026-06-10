export const legacyRedirectTargets = {
  backtests: "/research/strategy-validation",
  brokers: "/settings/trading-access",
  instruments: "/research/instrument-pool",
  marketData: "/data/items",
  markets: "/research/market-rules",
  news: "/research/event-radar",
  orders: "/trading/plans",
  performance: "/reviews/performance",
  portfolio: "/trading/positions",
  risk: "/trading/risk",
  sessions: "/settings/account-security",
  strategies: "/research/strategy-validation",
  system: "/settings/system",
  watchlists: "/research/instrument-pool",
} as const;

export type LegacyRedirectKey = keyof typeof legacyRedirectTargets;

export function getLegacyRedirectTarget(key: LegacyRedirectKey) {
  return legacyRedirectTargets[key];
}
