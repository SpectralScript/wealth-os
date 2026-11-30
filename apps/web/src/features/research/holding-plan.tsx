import { useMutation, useQuery } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/cursor-pager";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { strategyCodes, strategyLabel } from "@/features/strategies/strategy-board-config";
import { createRequestId } from "@/lib/api/core";
import { fetchHoldingPresets, freezeHoldingStudy, type HoldingCreate, type HoldingPolicy, type HoldingStudy } from "@/lib/api/holding-research";
import { fetchResearchHypotheses } from "@/lib/api/research-judgments";

import type { JudgmentAccess } from "./research-evidence";

const costs = [
  ["initial_cash", "单事件本金（元）", 100000, 1, 1000000000, 0.01],
  ["quantity", "计划买入（份）", 1000, 1, 1000000, 1],
  ["broker_bps", "佣金（基点）", 3, 0, 100, 0.01],
  ["min_commission", "最低佣金（元）", 5, 0, 1000, 0.01],
  ["slippage_bps", "滑点（基点）", 5, 0, 100, 0.01],
  ["participation", "成交容量比例", 0.1, 0.000001, 1, 0.000001],
] as const;

function PolicyFields({ policy, disabled }: { policy: HoldingPolicy; disabled: boolean }) {
  const id = useId();
  return <FieldGroup className="grid gap-3 sm:grid-cols-2">
    <Field><FieldLabel htmlFor={`${id}-confirmation`}>确认期限（交易日）</FieldLabel>
      <Input id={`${id}-confirmation`} name="confirmation_limit" type="number" min={1} max={250} step={1} required
        disabled={disabled} defaultValue={policy.confirmation_limit} /></Field>
    {[["feedback", "反馈窗口（交易日）", policy.feedback_windows], ["holding", "持有对照窗口（交易日）", policy.holding_windows]].map(([key, label, values]) => (
      <Field key={String(key)}><FieldLabel htmlFor={`${id}-${key}`}>{label}</FieldLabel>
        <Input id={`${id}-${key}`} name={String(key)} required disabled={disabled} defaultValue={Array.isArray(values) ? values.join(", ") : ""}
          aria-describedby={`${id}-${key}-help`} />
        <FieldDescription id={`${id}-${key}-help`}>按从小到大的顺序用逗号分隔。</FieldDescription>
      </Field>
    ))}
    <Field><FieldLabel htmlFor={`${id}-review`}>时间退出复核日</FieldLabel>
      <Input id={`${id}-review`} name="review_after" type="number" min={1} max={60} step={1} required disabled={disabled} defaultValue={policy.review_after}
        aria-describedby={`${id}-review-help`} />
      <FieldDescription id={`${id}-review-help`}>选择一个反馈窗口。该日收盘后复核，最早次日尝试退出。</FieldDescription>
    </Field>
    <Field><FieldLabel htmlFor={`${id}-price`}>价格反馈下界（R）</FieldLabel>
      <Input id={`${id}-price`} name="price_floor_r" type="number" min={-20} max={20} step="any" required disabled={disabled} defaultValue={policy.price_floor_r ?? 0} />
    </Field>
    <Field><FieldLabel htmlFor={`${id}-residual`}>累计残差下界</FieldLabel>
      <Input id={`${id}-residual`} name="residual_floor" type="number" min={-3} max={3} step="any" required disabled={disabled} defaultValue={policy.residual_floor ?? 0}
        aria-describedby={`${id}-residual-help`} />
      <FieldDescription id={`${id}-residual-help`}>按小数填写。低于各自下界时触发提前退出实验。</FieldDescription>
    </Field>
  </FieldGroup>;
}

export function HoldingPlanForm({ access, onSaved }: { access: JudgmentAccess; onSaved: (row: HoldingStudy) => void }) {
  const id = useId();
  const [strategy, setStrategy] = useState<HoldingCreate["strategy"]>("C1");
  const [design, setDesign] = useState<NonNullable<HoldingCreate["design"]>>("historical");
  const [hypothesis, setHypothesis] = useState("");
  const [cursor, setCursor] = useState("");
  const [error, setError] = useState("");
  const [key] = useState(createRequestId);
  const settings = useQuery({ queryKey: ["holding-presets", access.owner, access.id], retry: false,
    queryFn: ({ signal }) => fetchHoldingPresets(access.token, access.id, signal) });
  const hypotheses = useQuery({ queryKey: ["holding-hypotheses", access.owner, access.id, cursor], retry: false,
    queryFn: ({ signal }) => fetchResearchHypotheses(access.token, access.id, cursor, signal) });
  const plan = useMutation({ mutationFn: (input: HoldingCreate) => freezeHoldingStudy(access.token, access.id, input, key), onSuccess: onSaved });
  const group = strategy.startsWith("A") ? strategy : strategy[0];
  const example = settings.data?.[group];
  const active = (hypotheses.data?.items ?? []).filter((row) => row.status === "active");

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!example || !hypothesis) return;
    const form = new FormData(event.currentTarget);
    const read = (name: string) => String(form.get(name) ?? "").trim();
    const windows = (field: string) => read(field).split(/[\s,，]+/u).filter(Boolean).map(Number);
    const feedback = windows("feedback");
    const holding = windows("holding");
    const review = Number(read("review_after"));
    if (!feedback.includes(review) || ![feedback, holding].every((items) => items.length &&
        items.every((item, i) => Number.isInteger(item) && item > 0 && (i === 0 || item > items[i - 1])))) {
      setError("反馈与持有窗口须使用递增正整数，退出复核日应在反馈窗口中。");
      return;
    }
    setError("");
    plan.mutate({
      title: read("title"), hypothesis_id: hypothesis, strategy, design,
      confirmation_rule: read("confirmation_rule"), holding_hypothesis: read("holding_hypothesis"),
      policy: { confirmation_limit: Number(read("confirmation_limit")), feedback_windows: feedback,
        holding_windows: holding, review_after: review, price_floor_r: Number(read("price_floor_r")),
        residual_floor: Number(read("residual_floor")) },
      cost: { initial_cash: read("initial_cash"), quantity: Number(read("quantity")), broker_bps: read("broker_bps"),
        min_commission: read("min_commission"), slippage_bps: read("slippage_bps"), participation: read("participation") },
    });
  }

  return <form onSubmit={submit} className="flex flex-col gap-4">
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Field><FieldLabel htmlFor={`${id}-title`}>研究名称</FieldLabel>
        <Input id={`${id}-title`} name="title" required maxLength={160} disabled={plan.isPending} /></Field>
      <Field><FieldLabel htmlFor={`${id}-hypothesis`}>有效假设版本</FieldLabel>
        <Select value={hypothesis} onValueChange={setHypothesis} disabled={plan.isPending || !active.length}>
          <SelectTrigger id={`${id}-hypothesis`} className="w-full"><SelectValue placeholder="选择已登记的假设" /></SelectTrigger>
          <SelectContent><SelectGroup>{active.map((row) => <SelectItem key={row.id} value={row.id}>{row.title} · 第 {row.version} 版</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
        {hypotheses.isError ? <ApiErrorAlert error={hypotheses.error} onRetry={() => void hypotheses.refetch()} /> : null}
        {hypotheses.data && !active.length ? <FieldDescription>本页暂无有效假设。<a href="#hypotheses" className="underline underline-offset-4">查看研究假设</a></FieldDescription> : null}
        {hypotheses.data && (cursor || hypotheses.data.next_cursor) ? <Pager cursor={cursor} next={hypotheses.data.next_cursor}
          onChange={(value) => { setHypothesis(""); setCursor(value); }} disabled={hypotheses.isFetching || plan.isPending} /> : null}
      </Field>
      <Field><FieldLabel htmlFor={`${id}-strategy`}>子策略</FieldLabel>
        <Select value={strategy} onValueChange={(value) => setStrategy(value as typeof strategy)} disabled={plan.isPending}>
          <SelectTrigger id={`${id}-strategy`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{strategyCodes.map((value) => <SelectItem key={value} value={value}>{strategyLabel(value)}</SelectItem>)}</SelectGroup></SelectContent>
        </Select></Field>
      <Field><FieldLabel htmlFor={`${id}-design`}>验证方式</FieldLabel>
        <Select value={design} onValueChange={(value) => setDesign(value === "prospective" ? "prospective" : "historical")} disabled={plan.isPending}>
          <SelectTrigger id={`${id}-design`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="historical">历史对照</SelectItem>
            <SelectItem value="prospective">前向登记</SelectItem></SelectGroup></SelectContent>
        </Select></Field>
      <Field><FieldLabel htmlFor={`${id}-confirmation-rule`}>右侧确认条件</FieldLabel>
        <Textarea id={`${id}-confirmation-rule`} name="confirmation_rule" required maxLength={1000} rows={2} disabled={plan.isPending} /></Field>
      <Field><FieldLabel htmlFor={`${id}-holding-thesis`}>持有依据及失效条件</FieldLabel>
        <Textarea id={`${id}-holding-thesis`} name="holding_hypothesis" required maxLength={1000} rows={2} disabled={plan.isPending} /></Field>
    </FieldGroup>
    {settings.isPending ? <LoadingState>正在读取初始研究窗口</LoadingState> : null}
    {settings.isError ? <ApiErrorAlert error={settings.error} onRetry={() => void settings.refetch()} /> : null}
    {example ? <PolicyFields key={group} policy={example} disabled={plan.isPending} /> : null}
    {error ? <FieldError>{error}</FieldError> : null}
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">模拟成交与费用</summary>
      <FieldGroup className="mt-3 grid gap-3 sm:grid-cols-2">{costs.map(([name, label, value, min, max, step]) => (
        <Field key={name}><FieldLabel htmlFor={`${id}-${name}`}>{label}</FieldLabel>
          <Input id={`${id}-${name}`} name={name} type="number" defaultValue={value} min={min} max={max} step={step} required disabled={plan.isPending} />
        </Field>
      ))}</FieldGroup>
    </details>
    {plan.isError ? <ApiErrorAlert error={plan.error} /> : null}
    <Button type="submit" className="w-fit" disabled={!example || !hypothesis || plan.isPending}>{plan.isPending ? "正在冻结" : "冻结研究方案"}</Button>
  </form>;
}
