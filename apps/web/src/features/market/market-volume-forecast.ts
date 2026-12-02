import type {
  IPrimitivePaneRenderer, IPrimitivePaneView, ISeriesPrimitive, Logical, SeriesAttachedParameter,
} from "lightweight-charts";

import type { OpenApiSchemas } from "@/types/openapi.generated";

export type MarketVolumeForecast = OpenApiSchemas["MarketVolumeForecastRead"];

export class MarketVolumeForecastMarker implements ISeriesPrimitive {
  private point?: { date: string; estimate: number; actual: number };
  private attachedSeries?: SeriesAttachedParameter;
  private readonly renderer: IPrimitivePaneRenderer = {
    draw: (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => {
      const binding = this.attachedSeries;
      const point = this.point;
      if (!binding || !point) return;
      const scale = binding.chart.timeScale();
      const x = scale.timeToCoordinate(point.date);
      const top = binding.series.priceToCoordinate(point.estimate);
      const bottom = binding.series.priceToCoordinate(point.actual);
      if (x === null || x < 0 || x >= mediaSize.width || top === null || bottom === null) return;
      const halfWidth = Math.min(20, Math.max(10, scale.options().barSpacing * 0.45));
      context.save();
      context.strokeStyle = this.color;
      context.lineWidth = 1.5;
      context.setLineDash([3, 2]);
      context.beginPath();
      context.moveTo(x, bottom);
      context.lineTo(x, top);
      context.moveTo(x - halfWidth, top);
      context.lineTo(x + halfWidth, top);
      context.stroke();
      context.restore();
    }),
  };
  private readonly views: readonly IPrimitivePaneView[] = [{
    zOrder: () => "top",
    renderer: () => this.renderer,
  }];

  constructor(private readonly color: string) {}

  attached(binding: SeriesAttachedParameter) {
    this.attachedSeries = binding;
  }

  detached() {
    this.attachedSeries = undefined;
  }

  setForecast(forecast: MarketVolumeForecast | undefined, actual: number | null | undefined) {
    const next = forecast && actual != null
      ? { date: forecast.trade_date, estimate: forecast.estimated_close_volume, actual }
      : undefined;
    const previous = this.point;
    if (next?.date === previous?.date && next?.estimate === previous?.estimate &&
        next?.actual === previous?.actual) return;
    this.point = next;
    this.attachedSeries?.requestUpdate();
  }

  paneViews() {
    return this.views;
  }

  autoscaleInfo(start: Logical, end: Logical) {
    if (!this.point) return null;
    const index = this.attachedSeries?.chart.timeScale().timeToIndex(this.point.date);
    const estimate = this.point.estimate;
    return index != null && index >= start && index <= end
      ? { priceRange: { minValue: estimate, maxValue: estimate } }
      : null;
  }
}
