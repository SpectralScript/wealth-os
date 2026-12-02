import type { IPrimitivePaneRenderer, IPrimitivePaneView, ISeriesPrimitive, SeriesAttachedParameter } from "lightweight-charts";

import type { KeyPriceLine } from "./market-price-structure";

const labelHeight = 18;
const gap = 4;
const inset = 5;
const leaderWidth = 14;
const rowSpacing = labelHeight + gap;

export type PriceLabelAnchor = { anchor: number; width: number };
type PriceLabelPlacement = { left: number; right: number; center: number };

export function placePriceLabels<T extends PriceLabelAnchor>(labels: readonly T[], width: number, height: number) {
  if (height < labelHeight) return [];
  const minCenter = labelHeight / 2;
  const right = width - inset;
  const capacity = 1 + Math.floor((height - labelHeight) / rowSpacing);
  const ordered = labels.filter(({ width }) => right - width >= leaderWidth + inset)
    .slice(0, capacity).sort((a, b) => a.anchor - b.anchor);
  const groups: { sum: number; count: number }[] = [];
  // 扣除固定行距后，合并发生冲突的相邻标签，以均值平衡上下位移。
  ordered.forEach(({ anchor }, index) => {
    const group = { sum: anchor - index * rowSpacing, count: 1 };
    let previous = groups.at(-1);
    while (previous && previous.sum / previous.count > group.sum / group.count) {
      group.sum += previous.sum;
      group.count += previous.count;
      groups.pop();
      previous = groups.at(-1);
    }
    groups.push(group);
  });
  const maxBase = height - minCenter - (ordered.length - 1) * rowSpacing;
  const centers = groups.flatMap(({ sum, count }) =>
    Array<number>(count).fill(Math.max(minCenter, Math.min(sum / count, maxBase))));
  return ordered.map((label, index): T & PriceLabelPlacement => ({
    ...label, left: right - label.width, right, center: centers[index] + index * rowSpacing,
  }));
}

export class MarketPriceLabels implements ISeriesPrimitive {
  private lines: readonly KeyPriceLine[] = [];
  private firstDate = "";
  private chart?: SeriesAttachedParameter;
  private readonly views: readonly IPrimitivePaneView[] = [{
    zOrder: () => "top",
    renderer: () => this.renderer,
  }];
  private readonly renderer: IPrimitivePaneRenderer = {
    draw: (target) => target.useMediaCoordinateSpace(({ context, mediaSize: { width, height } }) => {
      const chart = this.chart;
      if (!chart || !this.lines.length) return;
      const scale = chart.chart.timeScale();
      context.font = `11px ${this.font}`;
      const labels = this.lines.flatMap((line) => {
        const anchor = chart.series.priceToCoordinate(line.price);
        // 价位可能来自预热数据。基准 K 线早于已加载历史时，横线从可见区左边进入。
        const origin = scale.timeToCoordinate(line.originOn) ?? (line.originOn < this.firstDate ? 0 : null);
        if (anchor == null || anchor < 0 || anchor > height || origin == null || origin >= width) return [];
        const start = Math.max(0, origin);
        const color = this.colors[line.tone];
        context.beginPath();
        context.moveTo(start, anchor);
        context.lineTo(width, anchor);
        context.strokeStyle = color;
        context.lineWidth = 1;
        context.setLineDash(line.tone === "midpoint" ? [1, 2] : [2, 2]);
        context.stroke();
        const full = line.labels.join(" · ");
        const compact = line.labels.length > 1 ? `${line.labels[0]}等` : full;
        const title = context.measureText(`${full} ${line.value}`).width + 12 <= width / 2 ? full : compact;
        const text = `${title} ${line.value}`;
        return [{ anchor, start, text, width: Math.ceil(context.measureText(text).width) + 12, color }];
      });
      context.setLineDash([]);
      const placed = placePriceLabels(labels, width, height);
      if (!placed.length) return;
      const leaderStart = Math.min(...placed.map(({ left }) => left)) - leaderWidth;
      for (const { left, right, center, anchor, start, color } of placed) {
        if (Math.abs(center - anchor) < 0.5) continue;
        const from = Math.max(start, leaderStart);
        const connectRight = from >= left - 3;
        const entry = connectRight ? right : left;
        const first = connectRight ? Math.max(from, right) : from;
        const elbow = connectRight ? width : Math.min(left, first + leaderWidth - 3);
        context.beginPath();
        context.moveTo(first, anchor);
        context.lineTo(Math.min(first + 3, elbow), anchor);
        context.lineTo(elbow, center);
        context.lineTo(entry, center);
        context.strokeStyle = color;
        context.lineWidth = 1;
        context.stroke();
      }
      context.textBaseline = "middle";
      for (const label of placed) {
        const top = label.center - labelHeight / 2;
        context.beginPath();
        context.roundRect(label.left, top, label.width, labelHeight, 3);
        context.fillStyle = this.surface;
        context.fill();
        context.strokeStyle = label.color;
        context.stroke();
        context.fillStyle = this.text;
        context.fillText(label.text, label.left + 6, label.center);
      }
    }),
  };

  constructor(
    private readonly colors: Record<KeyPriceLine["tone"], string>,
    private readonly surface: string,
    private readonly text: string,
    private readonly font: string,
  ) {}

  attached(chart: SeriesAttachedParameter) {
    this.chart = chart;
  }

  detached() {
    this.chart = undefined;
  }

  paneViews() {
    return this.views;
  }

  setLines(lines: readonly KeyPriceLine[], firstDate: string) {
    this.lines = lines;
    this.firstDate = firstDate;
    this.chart?.requestUpdate();
  }
}
