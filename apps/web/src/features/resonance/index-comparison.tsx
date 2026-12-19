import { useQueries } from "@tanstack/react-query";
import type { ComponentProps } from "react";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { useSession } from "@/features/auth/session-context";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import { ApiClientError, getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type IndexRead = OpenApiSchemas["IndexComparisonRead"];
const indices = [
  ["000001.SH", "上证指数", "--chart-2"],
  ["000300.SH", "沪深300", "--chart-3"],
  ["000852.SH", "中证1000", "--chart-4"],
  ["000688.SH", "科创50", "--chart-5"],
  ["399006.SZ", "创业板指", "--market-rise"],
] as const satisfies readonly (readonly [IndexRead["symbol"], string, string])[];

type Props = ComponentProps<typeof MetricSeriesChart> & {
  mode: "gain" | "nav" | "off";
  frozenSse?: boolean;
};

export function IndexComparisonChart({ mode, frozenSse, ...chart }: Props) {
  if (mode === "off") return <MetricSeriesChart {...chart} />;
  return <WithIndices {...chart} mode={mode} frozenSse={frozenSse} />;
}

function WithIndices({ mode, frozenSse, plots, ...chart }: Props) {
  const { accessToken, user } = useSession();
  const { start, end } = chart.range;
  const requested = indices.filter(([symbol]) => !frozenSse || symbol !== "000001.SH");
  const queries = useQueries({
    queries: requested.map(([symbol]) => ({
      queryKey: ["index-comparison", user?.id, symbol, start, end],
      enabled: Boolean(accessToken && user),
      staleTime: 180_000,
      retry: false,
      queryFn: ({ signal }: { signal: AbortSignal }) => getJson<IndexRead>(
        `/api/v1/market-monitor/index-comparison/${symbol}?${new URLSearchParams({ start, end })}`,
        accessToken, signal,
      ),
    })),
  });
  // 按账本日期对齐，缺报保留断点，避免引入没有账户记录的交易日。
  const dates = [...new Set(plots.flatMap((p) => p.points.map(([day]) => day)))].sort();
  const notes: string[] = [];
  const retry: number[] = [];
  const benchmarks: MetricPlotSeries[] = [];
  queries.forEach(({ data, error, isPending }, i) => {
    const [symbol, name, color] = requested[i];
    if (!accessToken || !user || isPending) return;
    if (error instanceof ApiClientError && error.isPermissionDenied) {
      notes.push(name + "无行情权限");
      return;
    }
    if (error || !data || data.symbol !== symbol || data.status === "unavailable") {
      notes.push(name + "加载失败");
      retry.push(i);
      return;
    }
    if (data.status === "unconfigured") {
      notes.push(name + "未配置行情源");
      return;
    }
    const points = dates.map((day): [string, number | null] => {
      const value = data.values[day];
      return [day, Number.isFinite(value) && value > 0 ? value - (mode === "gain" ? 1 : 0) : null];
    });
    const first = points.findIndex(([, value]) => value != null);
    if (data.status === "delayed") {
      notes.push(name + "行情延迟");
      retry.push(i);
    }
    if (first < 0) {
      notes.push(name + "区间内无行情");
      return;
    }
    if (!data.used_previous_close) notes.push(name + "从 " + Object.keys(data.values).sort()[0] + " 收盘起算");
    const missing = points.slice(first).filter(([, value]) => value == null).length;
    if (missing) notes.push(name + "缺 " + missing + " 期");
    // 多策略同图时沿用公共图表的交替线型与五色顺序，避免重复的颜色和线型组合。
    benchmarks.push({
      id: symbol, name, chart: "line", points,
      color: plots.length > 1 && !frozenSse ? undefined : color,
      unit: mode === "gain" ? "percent" : "number",
      unitLabel: mode === "gain" ? "累计收益率" : "净值",
    });
  });
  return (
    <>
      <MetricSeriesChart {...chart} plots={[...plots, ...benchmarks]} />
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground" role="status">
        <span>价格指数按首日昨收起算，缺失日期留空。点击图例可切换曲线。</span>
        {!accessToken || !user ? "登录后可查看指数。" : queries.some((q) => q.isPending) && (
          <LoadingState inline>正在加载指数行情</LoadingState>
        )}
        {notes.length > 0 && <span>{notes.join("，")}。</span>}
        {retry.length > 0 && (
          <Button type="button" size="sm" variant="outline" disabled={retry.some((i) => queries[i].isFetching)}
            onClick={() => retry.forEach((i) => void queries[i].refetch())}>
            重试指数行情
          </Button>
        )}
      </div>
    </>
  );
}
