import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { createRequestId } from "@/lib/api/core";
import type { HoldingDetail } from "@/lib/api/holding-research";
import { fetchProtectionPreset, freezeProtectionStudy, type ProtectionPlan, type ProtectionPolicy } from "@/lib/api/protection-research";

import { protectionExitLabel } from "./holding-labels";

import type { JudgmentAccess } from "./research-evidence";

type Dimension = ProtectionPolicy["edge_dimensions"][number];
export const dimensionLabels: Record<Dimension, string> = {
  midterm: "中期趋势", structure: "价格结构", relative: "相对强度", breadth: "行业广度", fundamental: "基本面", feedback: "后续反馈",
};
const dimensions = Object.keys(dimensionLabels) as Dimension[];
const thresholds = [
  ["atr_period", "Wilder ATR（交易日）", 2, 120, 1],
  ["risk_limit_r", "生存风险线（亏损 R）", 0.1, 10, 0.1],
  ["trend_sessions", "结构连续确认（交易日）", 1, 10, 1],
  ["trend_minimum", "趋势转弱最少维度", 1, 6, 1],
  ["recovery_sessions", "退出后恢复观察（交易日）", 1, 60, 1],
] as const;

function DimensionFields({ group, values, onChange, disabled, requireStructure = false }: {
  group: string; values: Dimension[]; onChange: (items: Dimension[]) => void; disabled: boolean; requireStructure?: boolean;
}) {
  const uid = useId();
  return <FieldGroup className="flex flex-wrap gap-3" aria-label={group}>
    {dimensions.map((dimension) => <Field key={dimension} orientation="horizontal" className="w-fit">
      <Checkbox id={`${uid}-${dimension}`} checked={values.includes(dimension)}
        disabled={disabled || (requireStructure && dimension === "structure")}
        onCheckedChange={(checked) => onChange(checked ? [...values, dimension] : values.filter((value) => value !== dimension))} />
      <FieldLabel htmlFor={`${uid}-${dimension}`}>{dimensionLabels[dimension]}</FieldLabel>
    </Field>)}
  </FieldGroup>;
}

function PlanFields({ access, holding, policy, objective, done }: {
  access: JudgmentAccess; holding: HoldingDetail; policy: ProtectionPolicy; objective: string; done: (id: string) => void;
}) {
  const id = useId();
  const [horizon, setHorizon] = useState(String(policy.horizon));
  const [timeEdge, setTimeEdge] = useState(policy.time_edge);
  const [edge, setEdge] = useState(policy.edge_dimensions);
  const [trend, setTrend] = useState(policy.trend_dimensions);
  const [trails, setTrails] = useState(policy.trails.map((row) => ({ ...row, id: createRequestId() })));
  const [error, setError] = useState("");
  const [key] = useState(createRequestId);
  const mutation = useMutation({ mutationFn: (input: ProtectionPlan) => freezeProtectionStudy(access.token, access.id, holding.id, input, key),
    onSuccess: (row) => done(row.id) });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const read = (name: string) => String(values.get(name) ?? "").trim();
    const configs = trails.map((row) => ({ activation_r: Number(read(`${row.id}-start`)), atr_multiple: Number(read(`${row.id}-atr`)) }));
    if (trend.length < Number(read("trend_minimum")) || new Set(configs.map((row) => `${row.activation_r}/${row.atr_multiple}`)).size !== configs.length) {
      setError("各保护参数需不同，趋势确认的维度数需达到所设门槛。");
      return;
    }
    setError("");
    mutation.mutate({
      title: read("title"), objective: read("objective"),
      policy: {
        horizon: Number(horizon), time_edge: timeEdge, edge_dimensions: edge, trend_dimensions: trend, trails: configs,
        atr_period: Number(read("atr_period")), risk_limit_r: Number(read("risk_limit_r")),
        trend_sessions: Number(read("trend_sessions")), trend_minimum: Number(read("trend_minimum")),
        recovery_sessions: Number(read("recovery_sessions")),
      },
    });
  }
  return <form onSubmit={submit} className="flex flex-col gap-4">
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Field><FieldLabel htmlFor={`${id}-title`}>退出实验名称</FieldLabel>
        <Input id={`${id}-title`} name="title" maxLength={160} required disabled={mutation.isPending} /></Field>
      <Field><FieldLabel htmlFor={`${id}-objective`}>该策略的退出依据</FieldLabel>
        <Textarea id={`${id}-objective`} name="objective" maxLength={1000} rows={2} required defaultValue={objective} disabled={mutation.isPending} /></Field>
      <Field><FieldLabel htmlFor={`${id}-horizon`}>共同持有上限</FieldLabel>
        <Select value={horizon} onValueChange={setHorizon} disabled={mutation.isPending}>
          <SelectTrigger id={`${id}-horizon`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{holding.policy.holding_windows.map((value) => <SelectItem key={value} value={String(value)}>{value} 个交易日</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
      </Field>
      <Field><FieldLabel htmlFor={`${id}-time`}>{protectionExitLabel("X2")}的时间判定</FieldLabel>
        <Select value={timeEdge} onValueChange={(value) => setTimeEdge(value as typeof timeEdge)} disabled={mutation.isPending}>
          <SelectTrigger id={`${id}-time`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="none">保留时间对照基线</SelectItem>
            <SelectItem value="price">采用原研究的价格反馈</SelectItem>
            <SelectItem value="residual">采用原研究的残差反馈</SelectItem></SelectGroup></SelectContent>
        </Select>
      </Field>
      {thresholds.map(([name, label, min, max, step]) => <Field key={name}><FieldLabel htmlFor={`${id}-${name}`}>{label}</FieldLabel>
        <Input id={`${id}-${name}`} name={name} type="number" min={min} max={max} step={step} defaultValue={policy[name]}
          required disabled={mutation.isPending} /></Field>)}
    </FieldGroup>
    <section aria-label={protectionExitLabel("X2")}><h4 className="mb-2 text-sm font-medium">{protectionExitLabel("X2")}维度</h4>
      <DimensionFields group={protectionExitLabel("X2")} values={edge} onChange={setEdge} disabled={mutation.isPending} />
    </section>
    <section aria-label={protectionExitLabel("X3")}><h4 className="mb-2 text-sm font-medium">{protectionExitLabel("X3")}维度</h4>
      <DimensionFields group={protectionExitLabel("X3")} requireStructure values={trend} onChange={setTrend} disabled={mutation.isPending} />
    </section>
    <section className="flex flex-col gap-3" aria-label="利润保护参数">
      <h4 className="text-sm font-medium">{protectionExitLabel("X4")}对照</h4>
      {trails.map((row, index) => <FieldGroup key={row.id} className="grid gap-3 sm:grid-cols-3">
        <Field><FieldLabel htmlFor={`${row.id}-start`}>方案 {index + 1} 激活（R）</FieldLabel>
          <Input id={`${row.id}-start`} name={`${row.id}-start`} type="number" min={0} max={20} step="any"
            defaultValue={row.activation_r} required disabled={mutation.isPending} /></Field>
        <Field><FieldLabel htmlFor={`${row.id}-atr`}>方案 {index + 1} ATR 倍数</FieldLabel>
          <Input id={`${row.id}-atr`} name={`${row.id}-atr`} type="number" min={0.1} max={20} step="any"
            defaultValue={row.atr_multiple} required disabled={mutation.isPending} /></Field>
        <Button type="button" size="sm" variant="outline" className="w-fit self-end" disabled={trails.length === 1 || mutation.isPending}
          onClick={() => setTrails((previous) => previous.filter((item) => item.id !== row.id))}>移除方案 {index + 1}</Button>
      </FieldGroup>)}
      {trails.length < 6 ? <Button type="button" variant="outline" size="sm" className="w-fit" disabled={mutation.isPending}
        onClick={() => {
          const newId = createRequestId();
          setTrails((previous) => [...previous, { id: newId, activation_r: 1, atr_multiple: 4 }]);
        }}>增加保护参数</Button> : null}
    </section>
    {error ? <FieldError>{error}</FieldError> : null}
    {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
    <FieldDescription>{protectionExitLabel("X1")}退出对所有方案生效。保护线在收盘更新，下一期才可用于触发。</FieldDescription>
    <Button type="submit" className="w-fit" disabled={mutation.isPending}>{mutation.isPending ? "正在冻结" : "冻结退出方案"}</Button>
  </form>;
}

export function ProtectionPlanForm({ access, holding, done }: {
  access: JudgmentAccess; holding: HoldingDetail; done: (id: string) => void;
}) {
  const query = useQuery({ queryKey: ["protection-preset", access.owner, access.id, holding.id], retry: false,
    queryFn: ({ signal }) => fetchProtectionPreset(access.token, access.id, holding.id, signal) });
  if (query.isPending) return <LoadingState>正在读取策略退出口径</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  return <PlanFields access={access} holding={holding} policy={query.data.policy} objective={query.data.objective} done={done} />;
}
