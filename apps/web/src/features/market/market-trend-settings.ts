export const trendQualityPeriods = ["短期", "中期", "长期"] as const;
export type TrendQualityPeriod = "off" | "0" | "1" | "2";

export type MarketTrendSettings = {
  ma: readonly { window: number; visible: boolean }[];
  slopes: readonly number[];
  showSlopes: boolean;
  acc: readonly number[];
  showAcc: boolean;
  qualityPeriod: TrendQualityPeriod;
  maTolerancePercent: number;
  zeroTolerancePercent: number;
};

export const defaultMarketTrend: MarketTrendSettings = {
  ma: [
    { window: 5, visible: true }, { window: 20, visible: true }, { window: 60, visible: true },
    { window: 10, visible: false }, { window: 120, visible: false }, { window: 250, visible: false },
  ],
  slopes: [5, 20, 60],
  showSlopes: true,
  acc: [5, 20],
  showAcc: true,
  qualityPeriod: "1",
  maTolerancePercent: 0.5,
  zeroTolerancePercent: 0.02,
};

export function marketTrendQuery(settings: MarketTrendSettings): Record<string, string> {
  return {
    trend_ma: settings.ma.filter((item, index) => index < 3 || item.visible).map((item) => item.window).join(","),
    trend_slopes: settings.slopes.join(","),
    trend_acc: settings.acc.join(","),
    trend_ma_tolerance: String(settings.maTolerancePercent / 100),
    trend_zero_tolerance: String(settings.zeroTolerancePercent / 100),
  };
}
