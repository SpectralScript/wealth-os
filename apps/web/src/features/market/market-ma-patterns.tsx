"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSession } from "@/features/auth/session-context";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketAnalysisRow } from "./market-analysis-row";
import { readMovingAveragePatternRules } from "./market-monitor-client";
import type { MarketTrendSettings } from "./market-trend-settings";

type Trend = OpenApiSchemas["MarketTrendPointRead"];
type Pattern = OpenApiSchemas["MovingAveragePatternRead"];

const dayScales = [
  [5, "约一周", "短线变化"], [10, "约两周", "短期趋势和回调"], [20, "约一个月", "波段趋势"],
  [60, "约一季度", "中期趋势"], [75, "约三个半月", "辅助观察中期反转"], [90, "约四个半月", "辅助观察中期趋势"],
] as const;

export function MarketMaPatterns({ trend, tradeDate, settings, formatPrice }: {
  trend: Trend | null | undefined;
  tradeDate: string;
  settings: MarketTrendSettings;
  formatPrice: (value: number) => string;
}) {
  const { accessToken, user } = useSession();
  const [requested, setRequested] = useState(false);
  const rules = useQuery({
    queryKey: ["market-ma-pattern-rules", "v2", user?.id],
    queryFn: ({ signal }) => readMovingAveragePatternRules(accessToken!, signal),
    enabled: requested && Boolean(accessToken),
    staleTime: 30 * 60_000,
    retry: false,
  });
  const loadRules = (open: boolean) => { if (open) setRequested(true); };
  const groups = new Map<Pattern["code"], Pattern[]>();
  for (const mark of trend?.ma_patterns ?? []) {
    const group = groups.get(mark.code);
    if (group) group.push(mark);
    else groups.set(mark.code, [mark]);
  }
  const ruleFeedback = rules.isPending && accessToken ? <LoadingState inline>正在读取均线规则…</LoadingState> : (
    <ContentLayout layout="grid" spacing="tight">
      <p className="text-muted-foreground">暂时无法读取均线规则。</p>
      {accessToken ? <Button type="button" variant="outline" size="sm" className="w-fit"
        onClick={() => void rules.refetch()}>重试</Button> : null}
    </ContentLayout>
  );
  const thresholds = `接近阈值 ${settings.maTolerancePercent}% · 近零阈值 ${settings.zeroTolerancePercent}%`;

  return <MarketAnalysisRow label="均线形态">
    {groups.size ? <ul aria-label="所选 K 线的均线标签" className="flex shrink-0 items-center gap-1">
      {[...groups].map(([code, marks]) => {
        const { label, status, confirmed_on } = marks[0];
        const definition = rules.data?.find((rule) => rule.code === code);
        const watching = status === "observing";
        const statusLabel = watching ? "观察中" : confirmed_on !== tradeDate ? "已确认" : null;
        const lineWindows = [...new Set(marks.flatMap((mark) => mark.windows))];
        return <li key={code}>
          <Popover onOpenChange={loadRules}>
            <PopoverTrigger asChild>
              <Button type="button" variant={watching ? "outline" : "secondary"} size="sm"
                className="h-6 gap-1 rounded-full px-2.5 text-xs font-normal">
                {label}{marks.length > 1 ? <span className="text-muted-foreground">{marks.length} 组</span> : null}
                {statusLabel ? <span className="text-muted-foreground">{statusLabel}</span> : null}
              </Button>
            </PopoverTrigger>
            <PopoverContent aria-label={label} align="start" sideOffset={6} collisionPadding={12}
              className="grid max-h-[var(--radix-popover-content-available-height)] w-80 max-w-[calc(100vw-2rem)] gap-2.5 overflow-y-auto p-3 text-sm">
              <p className="font-semibold">{label} <span className="ml-1 text-xs font-normal text-muted-foreground">{watching ? "观察中" : "已确认"}</span></p>
              {definition ? <p className="text-muted-foreground">{definition.description}</p> : null}
              <dl className="grid gap-1 text-xs tabular-nums">
                <dt className="text-muted-foreground">命中组合</dt>
                <dd>{marks.map((mark) => mark.windows.map((window) => `MA${window}`).join("／")).join("、")}</dd>
                <dt className="text-muted-foreground">所选日期的均线值</dt>
                <dd>{lineWindows.map((window) => {
                  const value = trend?.moving_averages[window];
                  return `MA${window} ${value == null ? "—" : formatPrice(value)}`;
                }).join(" · ")}</dd>
                <dt className="text-muted-foreground">确认日期</dt>
                <dd>{confirmed_on ?? (definition?.confirmation_rule ? "等待下一根 K 线收盘" : "等待本根 K 线收盘")}</dd>
              </dl>
              {definition ? <dl className="grid gap-1 border-t pt-2">
                <dt className="font-medium">量化规则</dt>
                <dd>{definition.rule}</dd>
                {definition.confirmation_rule ? <>
                  <dt className="font-medium">确认与失效</dt><dd>{definition.confirmation_rule}</dd>
                </> : null}
                {/阈值|宽度/.test(definition.rule) ? <dd className="text-xs text-muted-foreground">{thresholds}</dd> : null}
              </dl> : ruleFeedback}
            </PopoverContent>
          </Popover>
        </li>;
      })}
    </ul> : <span className="text-muted-foreground">{trend?.ma_patterns ? "本期未命中形态" : "均线样本不足"}</span>}
    <Dialog onOpenChange={loadRules}>
      <DialogTrigger asChild><Button type="button" variant="outline" size="sm" className="px-2">均线规则</Button></DialogTrigger>
      <DialogContent size="detail">
        <DialogHeader>
          <DialogTitle>均线形态量化规则</DialogTitle>
          <DialogDescription>MAₙ 为最近 N 根 K 线收盘价的算术平均。按所选周期和复权口径计算，窗口内缺少有效收盘时留空。</DialogDescription>
        </DialogHeader>
        <div className="grid gap-2 text-sm text-muted-foreground">
          <p>均线能平滑波动，周期越长，转向通常越滞后。MA20 反映近期收盘价格中枢，实际持仓成本取决于成交价格和数量。</p>
          <p>三条基准均线的宽度为最高均线减最低均线，再除以中期均线。每期均线变动以相邻两根的均线值计算。{thresholds}。</p>
          <dl aria-label="常用日均线" className="grid gap-1 sm:grid-cols-2">
            {dayScales.map(([window, scale, use]) => <div key={window} className="flex items-baseline gap-2">
              <dt className="min-w-10 font-medium text-foreground">MA{window}</dt><dd>{scale} · {use}</dd>
            </div>)}
          </dl>
        </div>
        {rules.data ? <dl className="divide-y text-sm">
          {rules.data.map(({ code, label, description, rule, confirmation_rule }) => (
            <div key={code} className="grid gap-1 py-2.5 sm:grid-cols-[8rem_minmax(0,1fr)] sm:gap-3">
              <dt className="font-medium">{label}</dt>
              <dd className="grid gap-1"><span className="text-muted-foreground">{description}</span>
                <span>{rule}</span>{confirmation_rule ? <span>{confirmation_rule}</span> : null}
              </dd>
            </div>
          ))}
        </dl> : ruleFeedback}
      </DialogContent>
    </Dialog>
  </MarketAnalysisRow>;
}
