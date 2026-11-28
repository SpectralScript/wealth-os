export function echartsThemeColor(style: CSSStyleDeclaration, token: string, fallback = "#64748b") {
  const channels = style.getPropertyValue(token).trim();
  // ECharts 悬浮高亮会重新解析颜色，ZRender 的 HSL 解析器要求三个通道以逗号分隔。
  return channels ? `hsl(${channels.split(/\s+/).join(", ")})` : fallback;
}
