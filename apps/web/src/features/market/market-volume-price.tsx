"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketAnalysisRow } from "./market-analysis-row";
import { MarketVolumeContext } from "./market-volume-context";

const ratio = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
type Rule = OpenApiSchemas["VolumePriceRuleRead"];
type Point = OpenApiSchemas["VolumePricePointRead"];

function readings(point: Point | null | undefined) {
  return [
    { label: "量比", text: point?.relative_volume == null ? "—" : ratio.format(point.relative_volume) },
    { label: "额比", text: point?.relative_amount == null ? "—" : ratio.format(point.relative_amount) },
    { label: "量分位", text: point?.volume_percentile == null ? "—" : percent.format(point.volume_percentile) },
  ];
}

function VolumeBasis({ point }: { point?: Point | null }) {
  return <div className="grid gap-1.5 text-xs leading-relaxed text-muted-foreground">
    <p>量比等于本根成交量除以此前 20 根同周期 K 线的成交量中位数。额比用同样的方法比较成交额，两项分别至少需要 10 个有效样本。</p>
    <p>常态振幅是同一窗口内最高与最低价对数差的中位数。</p>
    <p>量分位比较此前最多 60 根 K 线的成交量，至少 20 个有效样本，并列取中位秩。明确报告的零计入样本。</p>
    {point ? <p>当前量比样本 {point.baseline_count} 个，分位样本 {point.percentile_count} 个。
      {point.typical_range == null ? "" : ` 常态振幅 ${percent.format(point.typical_range)}。`}
      {point.observing ? " 本根尚未结束，标签可能随成交更新。" : ""}</p> : null}
  </div>;
}

export function MarketVolumePrice({ point, tradeDate, mainland, price }: {
  point?: Point | null; tradeDate: string; mainland: boolean; price: Intl.NumberFormat;
}) {
  const { accessToken, user } = useSession();
  const [requested, setRequested] = useState(false);
  const rules = useQuery({
    queryKey: ["market-volume-price-rules", user?.id],
    queryFn: ({ signal }) => getJson<Rule[]>("/api/v1/market-monitor/volume-price-rules", accessToken, signal),
    enabled: requested && Boolean(accessToken),
    staleTime: 30 * 60_000,
    retry: false,
  });
  const openRules = (open: boolean) => { if (open) setRequested(true); };
  const showRule = (rule: Rule) => <div key={rule.code} className="grid gap-0.5">
    <span className="font-medium">{rule.label}</span>
    <p className="text-muted-foreground">{rule.description}</p>
    <p>{rule.rule}</p>
  </div>;
  return <MarketAnalysisRow label="量价关系">
    {point?.analysis ? <MarketVolumeContext analysis={point.analysis} tradeDate={tradeDate} mainland={mainland}
      price={price} observing={point.observing} /> : null}
    {(point?.tags ?? []).map(({ code, label }) => {
      const rule = rules.data?.find((item) => item.code === code);
      return <Popover key={code} onOpenChange={openRules}>
        <PopoverTrigger asChild>
          <Button variant={point?.observing ? "outline" : "secondary"} size="sm"
            className="h-6 rounded-full px-2 text-xs font-normal">{label}</Button>
        </PopoverTrigger>
        <PopoverContent aria-label={label} align="start" collisionPadding={12}
          className="grid max-h-[var(--radix-popover-content-available-height)] w-80 max-w-[calc(100vw-1.5rem)] gap-2 overflow-y-auto p-3 text-xs">
          {rule ? showRule(rule) : <p>{rules.isFetching ? "正在读取量化规则…" : "量化规则暂不可用。"}</p>}
          <VolumeBasis point={point} />
          {point?.previous_relative_volume != null ? <p>上一根量比 {ratio.format(point.previous_relative_volume)}。</p> : null}
        </PopoverContent>
      </Popover>;
    })}
    <dl aria-label="所选 K 线量价指标" className="flex items-baseline gap-2 tabular-nums">
      {readings(point).map(({ label, text }) => <div key={label} className="inline-flex gap-1">
        <dt className="text-muted-foreground">{label}</dt><dd className="font-medium">{text}</dd>
      </div>)}
    </dl>
    {point?.observing ? <span className="text-muted-foreground">形成中</span> : null}
    <Popover onOpenChange={openRules}>
      <PopoverTrigger asChild><Button variant="ghost" size="sm" aria-label="查看量价量化规则"
        className="h-6 px-2 text-xs">量化规则</Button></PopoverTrigger>
      <PopoverContent align="start" collisionPadding={12} aria-label="量价量化规则"
        className="grid max-h-[var(--radix-popover-content-available-height)] w-96 max-w-[calc(100vw-1.5rem)] gap-3 overflow-y-auto p-3 text-xs">
        <VolumeBasis point={point} />
        {rules.data?.length ? rules.data.map(showRule) : <p>{rules.isFetching ? "正在读取量化规则…" : "量化规则暂不可用。"}</p>}
        {rules.isError ? <Button variant="outline" size="sm" className="w-fit" onClick={() => void rules.refetch()}>重试</Button> : null}
      </PopoverContent>
    </Popover>
  </MarketAnalysisRow>;
}
