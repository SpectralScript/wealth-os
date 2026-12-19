"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSession } from "@/features/auth/session-context";

import { MarketAnalysisRow } from "./market-analysis-row";
import { readMarketCandlePatternRules } from "./market-monitor-client";
import type { WealthMarketChartRow } from "./wealth-market-chart-data";

export function candlePatternStatus(
  { status, confirmed_on }: NonNullable<WealthMarketChartRow["candle_patterns"]>[number],
  tradeDate: string,
) {
  if (status === "observing") return "观察中";
  return confirmed_on && confirmed_on !== tradeDate ? "已确认" : null;
}

export function MarketCandlePatterns({ tags, tradeDate }: {
  tags: WealthMarketChartRow["candle_patterns"];
  tradeDate: string;
}) {
  const { accessToken, user } = useSession();
  const [requested, setRequested] = useState(false);
  const rules = useQuery({
    queryKey: ["market-candle-pattern-rules", "v3", user?.id],
    queryFn: ({ signal }) => readMarketCandlePatternRules(accessToken!, signal),
    enabled: requested && Boolean(accessToken),
    staleTime: 30 * 60_000,
    retry: false,
  });
  const loadRules = (open: boolean) => { if (open) setRequested(true); };

  return <MarketAnalysisRow label="K 线形态">
    {tags?.length ? <ul aria-label="所选 K 线的形态标签" className="flex shrink-0 items-center gap-1">
      {tags.map((tag) => {
        const { code, label, confirmed_on } = tag;
        const status = candlePatternStatus(tag, tradeDate);
        const definition = rules.data?.find((item) => item.code === code);
        return <li key={code}>
          <Popover onOpenChange={loadRules}>
            <PopoverTrigger asChild>
              <Button type="button" variant={tag.status === "observing" ? "outline" : "secondary"} size="sm"
                className="h-6 gap-1 rounded-full px-2.5 text-xs font-normal">
                {label} {status ? <span className="text-muted-foreground">{status}</span> : null}
              </Button>
            </PopoverTrigger>
            <PopoverContent aria-label={label} align="start" sideOffset={6} collisionPadding={12}
              className="grid max-h-[var(--radix-popover-content-available-height)] w-80 max-w-[calc(100vw-2rem)] gap-2.5 overflow-y-auto p-3 text-sm">
              <p className="font-semibold">{label} {status ? <span className="ml-1 text-xs font-normal text-muted-foreground">{status}</span> : null}</p>
              {definition ? <>
                <p className="text-muted-foreground">{definition.description}</p>
                {status ? <dl className="grid grid-cols-[auto_1fr] gap-x-3 text-xs">
                  <dt className="text-muted-foreground">确认日期</dt>
                  <dd className="tabular-nums">{confirmed_on ?? (definition.confirmation_rule ? "等待后续 K 线确认" : "等待本根 K 线收盘")}</dd>
                </dl> : null}
                <dl className="grid gap-1 border-t pt-2">
                  <dt className="font-medium">量化规则</dt>
                  <dd className="tabular-nums">{definition.rule}</dd>
                  {definition.confirmation_rule ? <>
                    <dt className="mt-1 font-medium">确认与失效</dt>
                    <dd className="tabular-nums">{definition.confirmation_rule}</dd>
                  </> : null}
                </dl>
                {/实体|振幅|上影|下影/.test(definition.rule) ? <p className="text-xs text-muted-foreground">
                  实体是开收盘价差的绝对值，振幅是最高价减最低价。
                  {/上影|下影/.test(definition.rule) ? "上影是最高价到实体上缘的距离，下影是实体下缘到最低价的距离。" : null}
                </p> : null}
              </> : rules.isPending && accessToken ? <LoadingState inline>正在读取形态规则…</LoadingState> : <ContentLayout layout="grid" spacing="tight">
                <p className="text-muted-foreground">暂时无法读取该形态的规则。</p>
                {accessToken ? <Button type="button" variant="outline" size="sm" className="w-fit"
                  onClick={() => void rules.refetch()}>重试</Button> : null}
              </ContentLayout>}
            </PopoverContent>
          </Popover>
        </li>;
      })}
    </ul> : <span className="text-muted-foreground">{tags ? "本期未识别到形态" : "暂无形态数据"}</span>}
    <Dialog onOpenChange={loadRules}>
      <DialogTrigger asChild><Button type="button" variant="outline" size="sm" className="px-2">量化规则</Button></DialogTrigger>
      <DialogContent size="detail">
        <DialogHeader>
          <DialogTitle>K 线形态量化规则</DialogTitle>
          <DialogDescription>按所选周期和复权口径判定。反包看开收盘实体，外包线看最高和最低价。需要后续收盘的形态在原 K 线上回标，并保留首次确认日期。</DialogDescription>
        </DialogHeader>
        <p className="text-sm text-muted-foreground">
          实体是开收盘价之差的绝对值。振幅是最高价与最低价之差。上影从实体上缘量到最高价，下影从最低价量到实体下缘。
          尚未收盘的 K 线仅供观察。需要后续确认的形态在失效或到期后撤下。
        </p>
        {rules.isPending && accessToken ? <LoadingState>正在读取形态规则…</LoadingState> : null}
        {rules.isError || !accessToken ? <EmptyState title="暂时无法读取形态规则"
          action={accessToken ? <Button type="button" variant="outline" size="sm" onClick={() => void rules.refetch()}>重试</Button> : undefined} /> : null}
        {rules.data?.length ? <dl className="divide-y text-sm">
          {rules.data.map(({ code, label, rule, confirmation_rule }) => <div key={code} className="grid gap-1 py-2.5 sm:grid-cols-[8rem_minmax(0,1fr)] sm:gap-3">
            <dt className="font-medium">{label}</dt>
            <dd className="grid gap-1 text-muted-foreground">
              <p>{rule}</p>
              {confirmation_rule ? <p>{confirmation_rule}</p> : null}
            </dd>
          </div>)}
        </dl> : null}
      </DialogContent>
    </Dialog>
  </MarketAnalysisRow>;
}
