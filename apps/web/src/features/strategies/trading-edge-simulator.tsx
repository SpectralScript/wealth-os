import { useQuery } from "@tanstack/react-query";
import { useId, useState, type ReactNode } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  previewEarningsValuation, previewFundamentalRepricing, previewResidualReturn, previewTradeExpectancy,
  type EarningsValuationRead, type ExpectancyRead, type FundamentalRepricingRead, type ResidualReturnRead,
} from "@/lib/api/trading-edge";

type NumberField<Key extends string> = { key: Key; label: string; min: number; max: number };

const expectancyDefaults = {
  win_rate_percent: "45", average_win_percent: "6", average_loss_percent: "3", round_trip_cost_percent: "0.30",
};
const expectancyFields: NumberField<keyof typeof expectancyDefaults>[] = [
  { key: "win_rate_percent", label: "胜率（%）", min: 0, max: 100 },
  { key: "average_win_percent", label: "平均盈利（%）", min: 0, max: 10_000 },
  { key: "average_loss_percent", label: "平均亏损幅度（%）", min: 0, max: 100 },
  { key: "round_trip_cost_percent", label: "单次完整交易成本（%）", min: 0, max: 100 },
];
const earningsDefaults = { start_eps: "1", end_eps: "1.2", start_pe: "10", end_pe: "11", cash_dividend_per_share: "0.2" };
const earningsFields: NumberField<keyof typeof earningsDefaults>[] = [
  { key: "start_eps", label: "期初每股收益（元）", min: 0.000001, max: 1_000_000 },
  { key: "end_eps", label: "期末每股收益（元）", min: 0.000001, max: 1_000_000 },
  { key: "start_pe", label: "期初市盈率（倍）", min: 0.000001, max: 1_000_000 },
  { key: "end_pe", label: "期末市盈率（倍）", min: 0.000001, max: 1_000_000 },
  { key: "cash_dividend_per_share", label: "期内每股现金股息（元）", min: 0, max: 1_000_000 },
];
const repricingDefaults = { future_eps: "5", pe: "25", reference_price: "100", current_eps: "4" };
const repricingFields: NumberField<keyof typeof repricingDefaults>[] = [
  { key: "future_eps", label: "假设未来每股收益（元）", min: 0.000001, max: 1_000_000 },
  { key: "pe", label: "假设市盈率（倍）", min: 0.000001, max: 1_000_000 },
  { key: "reference_price", label: "参考价格（元）", min: 0.000001, max: 1_000_000 },
  { key: "current_eps", label: "假设当前每股收益（元）", min: 0.000001, max: 1_000_000 },
];
const repricingPresets = {
  悲观: { future_eps: "3", pe: "20" }, 基准: { future_eps: "5", pe: "25" }, 乐观: { future_eps: "7", pe: "35" },
};
const residualDefaults = { market_percent: "5", industry_percent: "12", stock_percent: "25", market_beta: "1.0", industry_beta: "1.2" };
const residualFields: NumberField<keyof typeof residualDefaults>[] = [
  { key: "market_percent", label: "市场累计对数收益（%）", min: -500, max: 500 },
  { key: "industry_percent", label: "行业累计对数收益（%）", min: -500, max: 500 },
  { key: "stock_percent", label: "个股累计对数收益（%）", min: -500, max: 500 },
  { key: "market_beta", label: "市场 β", min: -20, max: 20 },
  { key: "industry_beta", label: "行业 β", min: -20, max: 20 },
];
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const signed = new Intl.NumberFormat("zh-CN", {
  style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero",
});
const ratio = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function TradingEdgeSimulator({ token, owner }: { token: string; owner: string }) {
  return <Dialog>
    <DialogTrigger asChild><Button variant="outline">交易优势演示</Button></DialogTrigger>
    <DialogContent className="sm:max-w-2xl">
      <DialogHeader>
        <DialogTitle>交易优势演示</DialogTitle>
        <DialogDescription>按输入假设计算，供理解收益与风险。实际策略表现可在回测总览核对。</DialogDescription>
      </DialogHeader>
      <Tabs defaultValue="expectancy">
        <TabsList aria-label="演示类型" className="h-auto flex-wrap justify-start">
          <TabsTrigger value="expectancy">单笔净期望</TabsTrigger>
          <TabsTrigger value="earnings">股票收益拆解</TabsTrigger>
          <TabsTrigger value="repricing">产业重估情景</TabsTrigger>
          <TabsTrigger value="residual">个股残差收益</TabsTrigger>
        </TabsList>
        <TabsContent value="expectancy">
          <ScenarioForm owner={owner} name="expectancy" initial={expectancyDefaults} fields={expectancyFields}
            calculate={(scenario, signal) => previewTradeExpectancy(token, scenario, signal)} render={expectancyResult} />
        </TabsContent>
        <TabsContent value="earnings">
          <p className="mb-3 text-sm text-muted-foreground">两端每股收益与市盈率须使用一致口径。现金股息按期初价格计量，且不再投资。</p>
          <ScenarioForm owner={owner} name="earnings" initial={earningsDefaults} fields={earningsFields}
            calculate={(scenario, signal) => previewEarningsValuation(token, scenario, signal)} render={earningsResult} />
        </TabsContent>
        <TabsContent value="repricing">
          <p className="mb-3 text-sm text-muted-foreground">虚构企业情景。结果仅反映设定的盈利与估值，股息、折现及交易成本留待另行评估。</p>
          <ScenarioForm owner={owner} name="repricing" initial={repricingDefaults} fields={repricingFields} presets={repricingPresets}
            calculate={(scenario, signal) => previewFundamentalRepricing(token, scenario, signal)} render={repricingResult} />
        </TabsContent>
        <TabsContent value="residual">
          <p className="mb-3 text-sm text-muted-foreground">用零截距和给定的 β 拆解累计对数收益。实际研究按历史估计窗拟合截距和 β。</p>
          <ScenarioForm owner={owner} name="residual" initial={residualDefaults} fields={residualFields}
            calculate={(scenario, signal) => previewResidualReturn(token, scenario, signal)} render={residualResult} />
        </TabsContent>
      </Tabs>
    </DialogContent>
  </Dialog>;
}

function ScenarioForm<Key extends string, Result>({ owner, name, initial, fields, presets, calculate, render }: {
  owner: string; name: string; initial: Record<Key, string>; fields: NumberField<Key>[];
  presets?: Record<string, Partial<Record<Key, string>>>;
  calculate: (values: Record<Key, string>, signal: AbortSignal) => Promise<Result>;
  render: (data: Result) => ReactNode;
}) {
  const field = useId();
  const [draft, setDraft] = useState(initial);
  const [scenario, setScenario] = useState(initial);
  const result = useQuery({
    queryKey: ["trading-edge-demo", owner, name, scenario],
    queryFn: ({ signal }) => calculate(scenario, signal),
    retry: false, staleTime: Infinity, gcTime: 0,
  });
  const changed = fields.some(({ key }) => draft[key] !== scenario[key]);
  return <div className="flex min-w-0 flex-col gap-4">
    <form className="flex min-w-0 flex-col gap-3" onSubmit={(event) => { event.preventDefault(); setScenario(draft); }}>
      {presets ? <div className="flex flex-wrap gap-2" role="group" aria-label="估值情景预设">
        {Object.entries(presets).map(([label, values]) => <Button key={label} type="button" size="sm" variant="outline"
          onClick={() => setDraft({ ...draft, ...values })}>{label}</Button>)}
      </div> : null}
      <FieldGroup className="grid grid-cols-2 gap-3">
        {fields.map(({ key, label, min, max }) => <Field key={key}>
          <FieldLabel htmlFor={`${field}-${key}`}>{label}</FieldLabel>
          <Input id={`${field}-${key}`} type="number" inputMode="decimal" required min={min} max={max} step="0.000001"
            value={draft[key]} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
        </Field>)}
      </FieldGroup>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!changed}>计算</Button>
        <Button type="button" variant="outline" onClick={() => { setDraft(initial); setScenario(initial); }}>恢复初始参数</Button>
      </div>
    </form>
    {changed ? <p role="status" className="text-sm text-muted-foreground">参数已修改，计算后查看结果。</p>
      : result.isPending ? <LoadingState>正在计算</LoadingState>
      : result.isError ? <ApiErrorAlert error={result.error} onRetry={() => void result.refetch()} />
      : <div className="flex min-w-0 flex-col gap-4" aria-live="polite">{render(result.data)}</div>}
  </div>;
}

function Metric({ label, children }: { label: string; children: ReactNode }) {
  return <div className="flex min-w-0 flex-col gap-1">
    <dt className="text-xs text-muted-foreground">{label}</dt>
    <dd className="break-words text-sm font-medium tabular-nums">{children}</dd>
  </div>;
}

function repricingResult(data: FundamentalRepricingRead) {
  return <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
    <Metric label="假设情景价格">{ratio.format(Number(data.price))} 元</Metric>
    <Metric label="相对参考价格变化">{signed.format(Number(data.relative_change))}</Metric>
    <Metric label="参考价格隐含每股收益">{ratio.format(Number(data.implied_eps))} 元</Metric>
    <Metric label="参考价格隐含盈利增长">{data.implied_eps_growth === null ? "待提供当前盈利" : signed.format(Number(data.implied_eps_growth))}</Metric>
  </dl>;
}

function expectancyResult(data: ExpectancyRead) {
  const expected = Number(data.expected_net_return);
  const breakEven = data.break_even_win_rate === null ? null : Number(data.break_even_win_rate);
  return <>
    <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
      <Metric label="单笔净收益期望">{signed.format(expected)}</Metric>
      <Metric label="盈亏平衡胜率">{breakEven == null ? "无唯一解" : percent.format(breakEven)}</Metric>
      <Metric label="平均盈亏比">{data.payoff_ratio === null ? "无法计算" : `${ratio.format(Number(data.payoff_ratio))} : 1`}</Metric>
      <Metric label="期望状态"><Badge variant={expected < 0 ? "destructive" : "secondary"}>
        {expected > 0 ? "正期望" : expected < 0 ? "负期望" : "盈亏平衡"}
      </Badge></Metric>
    </dl>
    {breakEven !== null && breakEven > 1 ? <p className="text-sm text-muted-foreground">在当前盈亏和成本下，100% 胜率也无法回本。</p> : null}
    <Separator />
    <section aria-label="亏损恢复" className="flex flex-col gap-3">
      <h3 className="text-sm font-medium">亏损后回本所需涨幅</h3>
      <dl className="grid grid-cols-3 gap-3 sm:grid-cols-4">
        {data.recovery.map((point) => <Metric key={point.loss_percent} label={`亏损 ${point.loss_percent}%`}>
          {point.required_return === null ? "无有限解" : signed.format(Number(point.required_return))}
        </Metric>)}
      </dl>
      <p className="text-xs text-muted-foreground">按亏损后的剩余本金计算，期间无外部资金流。</p>
    </section>
  </>;
}

function earningsResult(data: EarningsValuationRead) {
  return <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
    <Metric label="盈利变化（对数）">{signed.format(Number(data.earnings_log_return))}</Metric>
    <Metric label="估值变化（对数）">{signed.format(Number(data.valuation_log_return))}</Metric>
    <Metric label="价格收益（对数）">{signed.format(Number(data.price_log_return))}</Metric>
    <Metric label="价格收益">{signed.format(Number(data.price_return))}</Metric>
    <Metric label="现金股息收益">{signed.format(Number(data.cash_dividend_return))}</Metric>
    <Metric label="持有期含息收益">{signed.format(Number(data.holding_return))}</Metric>
  </dl>;
}

function residualResult(data: ResidualReturnRead) {
  return <dl className="grid grid-cols-2 gap-4">
    <Metric label="共同因素解释收益">{signed.format(Number(data.common_return))}</Metric>
    <Metric label="个股累计残差收益">{signed.format(Number(data.residual_return))}</Metric>
  </dl>;
}
