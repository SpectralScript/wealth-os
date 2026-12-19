"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { FieldGroup } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SelectField } from "@/components/ui/select-field";
import { useSession } from "@/features/auth/session-context";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketAnalysisRow } from "./market-analysis-row";
import { readMarketTrendStageRules } from "./market-monitor-client";
import type { WealthMarketChartRow } from "./wealth-market-chart-data";

export const trendStageStatus = { observing: "观察中", confirmed: "已确认" } as const;

const trendDirections = { up: "上行", down: "下行", sideways: "横向整理" } as const;
const trendCategories = [
  ["trend", "趋势与强弱"],
  ["consolidation", "延续与整理"],
  ["breakout", "突破与回踩"],
  ["reversal", "反转与筑顶筑底"],
] as const satisfies readonly (readonly [OpenApiSchemas["TrendStageRuleRead"]["category"], string])[];
const categoryOptions = trendCategories.map(([value, label]) => ({ value, label }));

function TrendRuleCatalog({ rules }: { rules: readonly OpenApiSchemas["TrendStageRuleRead"][] }) {
  const [category, setCategory] = useState<string>("trend");
  return <ContentLayout layout="grid" spacing="tight">
    <FieldGroup className="sm:w-56">
      <SelectField label="趋势标签分类" value={category} options={categoryOptions} onChange={setCategory} />
    </FieldGroup>
    <dl className="divide-y text-sm">
      {rules.filter((item) => item.category === category).map(({ code, label, description, rule, scope }) => (
        <div key={code} className="grid gap-1 py-2.5 sm:grid-cols-[7rem_minmax(0,1fr)] sm:gap-3">
          <dt className="font-medium">{label}{scope === "extended" ? <span className="block text-xs font-normal text-muted-foreground">扩展观察</span> : null}</dt>
          <dd className="grid gap-1"><span className="text-muted-foreground">{description}</span><span>{rule}</span></dd>
        </div>
      ))}
    </dl>
  </ContentLayout>;
}

export function MarketTrendStages({ stages, extended, onExtended }: {
  stages: WealthMarketChartRow["trend_stages"];
  extended: boolean;
  onExtended: (value: boolean) => void;
}) {
  const { accessToken, user } = useSession();
  const [requested, setRequested] = useState(false);
  const rules = useQuery({
    queryKey: ["market-trend-stage-rules", "v3", user?.id],
    queryFn: ({ signal }) => readMarketTrendStageRules(accessToken!, signal),
    enabled: requested && Boolean(accessToken),
    staleTime: 30 * 60_000,
    retry: false,
  });
  const catalog = rules.data;
  const visibleStages = stages?.filter((stage) => extended || stage.scope !== "extended");
  const loadRules = (open: boolean) => { if (open) setRequested(true); };
  const ruleFeedback = rules.isPending && accessToken ? <LoadingState inline>正在读取趋势规则…</LoadingState> : (
    <ContentLayout layout="grid" spacing="tight">
      <p className="text-muted-foreground">暂时无法读取趋势规则。</p>
      {accessToken ? <Button type="button" variant="outline" size="sm" className="w-fit"
        onClick={() => void rules.refetch()}>重试</Button> : null}
    </ContentLayout>
  );

  return <MarketAnalysisRow label="趋势判断">
    {visibleStages?.length ? <ul aria-label="所选 K 线的趋势标签" className="flex shrink-0 items-center gap-1">
      {visibleStages.map(({ code, label, status, direction, started_on, confirmed_on, scope }) => {
        const definition = catalog?.find((rule) => rule.code === code);
        return <li key={code}>
          <Popover onOpenChange={loadRules}>
            <PopoverTrigger asChild>
              <Button type="button" variant={status === "confirmed" ? "secondary" : "outline"} size="sm"
                className="h-6 gap-1 rounded-full px-2.5 text-xs font-normal">
                {label} <span className="text-muted-foreground">{trendStageStatus[status]}</span>
              </Button>
            </PopoverTrigger>
            <PopoverContent aria-label={label} align="start" sideOffset={6} collisionPadding={12}
              className="grid max-h-[var(--radix-popover-content-available-height)] w-80 max-w-[calc(100vw-2rem)] gap-2.5 overflow-y-auto p-3 text-sm">
              <p className="font-semibold">{label} <span className="ml-1 text-xs font-normal text-muted-foreground">{trendStageStatus[status]}</span></p>
                {scope === "extended" ? <p className="text-xs text-muted-foreground">扩展观察 · 产品口径</p> : null}
                {definition ? <p className="text-muted-foreground">{definition.description}</p> : null}
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
                <dt className="text-muted-foreground">方向</dt><dd>{trendDirections[direction]}</dd>
                <dt className="text-muted-foreground">阶段起点</dt><dd className="tabular-nums">{started_on}</dd>
                <dt className="text-muted-foreground">确认日期</dt><dd className="tabular-nums">{confirmed_on ?? "等待后续 K 线确认"}</dd>
              </dl>
              {definition ? <dl className="grid gap-1 border-t pt-2">
                <dt className="font-medium">量化规则</dt><dd className="tabular-nums">{definition.rule}</dd>
              </dl> : ruleFeedback}
            </PopoverContent>
          </Popover>
        </li>;
      })}
    </ul> : <span className="text-muted-foreground">{stages ? "暂无符合规则的阶段" : "趋势样本不足"}</span>}
    <Button type="button" variant={extended ? "secondary" : "ghost"} size="sm" aria-pressed={extended}
      className="h-6 px-2 text-xs" onClick={() => onExtended(!extended)}>扩展观察</Button>
    <Dialog onOpenChange={loadRules}>
      <DialogTrigger asChild><Button type="button" variant="outline" size="sm" className="px-2">趋势规则</Button></DialogTrigger>
      <DialogContent size="detail">
        <DialogHeader>
          <DialogTitle>趋势阶段量化规则</DialogTitle>
          <DialogDescription>使用所选周期和复权口径的收盘价。确认日期表示首次满足图形条件的 K 线。窗口与阈值是本系统固定口径，预测效力需另做样本外验证。</DialogDescription>
        </DialogHeader>
        {catalog ? <TrendRuleCatalog rules={catalog} /> : ruleFeedback}
      </DialogContent>
    </Dialog>
  </MarketAnalysisRow>;
}
