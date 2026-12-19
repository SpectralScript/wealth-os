export function echartsThemeColor(style: CSSStyleDeclaration, token: string, fallback = "#64748b") {
  const channels = style.getPropertyValue(token).trim();
  // ECharts 悬浮高亮会重新解析颜色，ZRender 的 HSL 解析器要求三个通道以逗号分隔。
  return channels ? `hsl(${channels.split(/\s+/).join(", ")})` : fallback;
}

export function financialTooltip(style: CSSStyleDeclaration) {
  const color = (token: string) => echartsThemeColor(style, token);
  return {
    renderMode: "richText" as const,
    confine: true,
    transitionDuration: 0,
    backgroundColor: color("--popover"),
    borderColor: color("--border"),
    padding: [9, 12],
    textStyle: { color: color("--foreground"), fontFamily: style.fontFamily, fontSize: 12, lineHeight: 20 },
    axisPointer: {
      type: "line" as const,
      lineStyle: { color: color("--muted-foreground"), width: 1, type: "dashed" as const },
    },
  };
}
