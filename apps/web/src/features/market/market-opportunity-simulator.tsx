"use client";

import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSession } from "@/features/auth/session-context";

import { readMarketOpportunitySimulation, type MarketSimulation } from "./market-monitor-client";
import { OpportunityResults } from "./market-opportunity-panel";

const options = {
  market: {
    M1: "M1 普涨牛市", M2: "M2 结构性牛市", M3: "M3 震荡市场", M4: "M4 下跌后的反弹",
    M5: "M5 持续下跌", M0: "M0 未知或混合",
  },
  sentiment: { ice: "冰点", repair: "修复", ferment: "发酵", climax: "高潮", retreat: "退潮" },
  risk: { normal: "正常", high: "偏高", extreme: "极高" },
  event: { preset: "场景预设", missing: "缺少证据", weak: "偏弱", neutral: "中性", strong: "显著正向" },
} satisfies { [Key in keyof MarketSimulation]: Record<MarketSimulation[Key], string> };
export function MarketOpportunitySimulator() {
  const id = useId();
  const { accessToken, user } = useSession();
  const [scenario, setScenario] = useState<MarketSimulation>({
    market: "M2", sentiment: "ferment", risk: "normal", event: "preset",
  });
  const query = useQuery({
    queryKey: ["market-opportunity-simulation", user?.id, scenario],
    queryFn: ({ signal }) => readMarketOpportunitySimulation(accessToken!, scenario, signal),
    enabled: !!accessToken, retry: false, staleTime: 60_000,
  });
  const update = <Key extends keyof MarketSimulation>(key: Key, value: MarketSimulation[Key]) => {
    setScenario((current) => ({ ...current, [key]: value }));
  };
  return <div className="grid min-w-0 gap-3">
    <FieldGroup className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <ScenarioSelect id={`${id}-market`} label="市场环境" values={options.market}
        selected={scenario.market} change={(value) => update("market", value)} />
      <ScenarioSelect id={`${id}-sentiment`} label="短线情绪" values={options.sentiment}
        selected={scenario.sentiment} change={(value) => update("sentiment", value)} />
      <ScenarioSelect id={`${id}-risk`} label="市场风险" values={options.risk}
        selected={scenario.risk} change={(value) => update("risk", value)} />
      <ScenarioSelect id={`${id}-event`} label="事件预期差" values={options.event}
        selected={scenario.event} change={(value) => update("event", value)} />
    </FieldGroup>
    <p className="text-xs text-muted-foreground">使用合成数据演示研究路由。策略表现仍待验证。</p>
    {query.data ? <OpportunityResults report={query.data} /> :
      query.isPending ? <div role="status"><LoadingState>正在计算模拟结果…</LoadingState></div> :
        <EmptyState title="暂时无法计算模拟结果"
          action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />}
  </div>;
}

function ScenarioSelect<Value extends string>({ id, label, values, selected, change }: {
  id: string; label: string; values: Record<Value, string>; selected: Value; change: (value: Value) => void;
}) {
  return <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={selected} onValueChange={(value) => change(value as Value)}>
      <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
      <SelectContent><SelectGroup>
        {Object.entries(values).map(([key, name]) => <SelectItem key={key} value={key}>{String(name)}</SelectItem>)}
      </SelectGroup></SelectContent>
    </Select>
  </Field>;
}
