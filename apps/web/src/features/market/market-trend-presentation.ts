export const maStates: Record<string, string> = {
  bullish: "多头排列", bearish: "空头排列", entangled: "均线缠绕", mixed: "均线分化",
};
export const slopeStates: Record<string, string> = {
  rising: "多周期上涨", pullback: "上涨中的短期调整", weakening: "上涨背景下走弱",
  rebound: "下跌中的短期反弹", recovery: "下跌背景下阶段性恢复", falling: "多周期下跌",
  sideways: "震荡或方向不明", mixed: "各周期方向分化",
};
export const accStates: Record<string, string> = {
  rising_faster: "上涨趋势强化", rising_slower: "上涨减速或开始调整", rising_steady: "上涨趋势相对稳定",
  falling_slower: "下跌减速或短期修复", falling_faster: "短期下跌加速", falling_steady: "下跌趋势相对稳定",
  flat_anchor: "基准趋势接近零",
};

const slopePercent = new Intl.NumberFormat("zh-CN", {
  style: "percent", minimumFractionDigits: 3, maximumFractionDigits: 3, signDisplay: "exceptZero",
});
const pointsPercent = new Intl.NumberFormat("zh-CN", {
  minimumFractionDigits: 3, maximumFractionDigits: 3, signDisplay: "exceptZero",
});
const qualityNumber = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const formatTrendSlope = (value: number) => slopePercent.format(value);
export const formatTrendAcceleration = (value: number) => pointsPercent.format(value * 100);
export const formatTrendQuality = (value: number) => qualityNumber.format(value);

export function describeRegressionFit(value: number) {
  if (value < 0.2) return "较弱";
  if (value < 0.5) return "一般";
  if (value < 0.7) return "较强";
  return "很强";
}
