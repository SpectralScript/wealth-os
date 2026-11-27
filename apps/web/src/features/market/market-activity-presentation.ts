import { formatMarketNumber } from "./market-monitor-client";

export const marketVolumeLabels = {
  very_low: "明显缩量", low: "活跃度偏低", normal: "正常活跃", high: "明显放量", very_high: "活跃度显著提升",
};

export const marketPriceVolumeLabels = {
  expanded_up: "放量上涨", expanded_down: "放量下跌", contracted_up: "缩量上涨",
  contracted_down: "缩量下跌", neutral: "量价常态",
};

export const formatTurnoverRatio = (value?: number | null) =>
  value == null ? "—" : `${formatMarketNumber(value)} 倍`;

export const formatMarketAmount = (value?: number | null) =>
  value == null ? "—" : value >= 1e12 ? `${formatMarketNumber(value / 1e12)} 万亿元`
    : `${formatMarketNumber(value / 1e8)} 亿元`;
