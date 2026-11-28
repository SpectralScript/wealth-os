import { useInfiniteQuery } from "@tanstack/react-query";
import { useId } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { fetchStrategyDirectory } from "@/lib/api/strategy-versions";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Plan = OpenApiSchemas["ResearchValidationPlan"];
type FrozenPlan = OpenApiSchemas["FrozenResearchValidation"];
type Mode = Plan["mode"];
export const validationModes = { out_of_sample: "样本外验证", forward: "前向验证" } satisfies Record<Mode, string>;
export type PlanDraft = { mode: Mode | ""; strategy: string; training: string; start: string; end: string; benchmark: string; parameters: string };
export const emptyPlan: PlanDraft = { mode: "", strategy: "", training: "", start: "", end: "", benchmark: "", parameters: "" };

function parseOverrides(input: string): Plan["parameter_overrides"] | undefined {
  let parameters: unknown;
  try {
    parameters = JSON.parse(input.trim() || "{}");
  } catch {
    return;
  }
  if (!parameters || typeof parameters !== "object" || Array.isArray(parameters)) return;
  const values = Object.values(parameters);
  if (values.some((value) => value !== null && typeof value !== "string" && typeof value !== "boolean"
    && (typeof value !== "number" || !Number.isFinite(value)))) return;
  return parameters as Plan["parameter_overrides"];
}

export function submittedValidationPlan(draft: PlanDraft): Plan | undefined {
  if (!draft.mode || !draft.strategy || !draft.start || !draft.end || draft.start >= draft.end || !draft.benchmark.trim()) return;
  if (draft.mode === "out_of_sample" && (!draft.training || draft.training >= draft.start)) return;
  const parameters = parseOverrides(draft.parameters);
  if (!parameters) return;
  return {
    mode: draft.mode, strategy_version_id: draft.strategy, start: draft.start, end: draft.end,
    training_end: draft.mode === "out_of_sample" ? draft.training : null,
    benchmark: draft.benchmark.trim(),
    parameter_overrides: parameters,
  };
}

export function ValidationPlanFields({ token, owner, draft, onChange, disabled }: {
  token: string; owner: string; draft: PlanDraft; onChange: (draft: PlanDraft) => void; disabled: boolean;
}) {
  const field = useId();
  const versions = useInfiniteQuery({
    queryKey: ["validation-plan-strategies", owner], initialPageParam: 0,
    queryFn: ({ pageParam, signal }) => fetchStrategyDirectory(token, pageParam, signal),
    getNextPageParam: (page) => page.next_offset ?? undefined,
    enabled: Boolean(draft.mode), retry: false, gcTime: 0,
  });
  const items = versions.data?.pages.flatMap((page) => page.items) ?? [];
  const invalidParameters = Boolean(draft.parameters.trim()) && !parseOverrides(draft.parameters);
  const invalidTraining = Boolean(draft.training && draft.start && draft.training >= draft.start);
  const invalidPeriod = Boolean(draft.start && draft.end && draft.start >= draft.end);
  return <FieldGroup className="gap-3">
    <Field>
      <FieldLabel htmlFor={`${field}-mode`}>验证方案（可选）</FieldLabel>
      <Select value={draft.mode || "none"} onValueChange={(value) => onChange({
        ...draft, mode: value === "none" ? "" : value as Mode,
      })} disabled={disabled}>
        <SelectTrigger id={`${field}-mode`} aria-describedby={`${field}-mode-help`} className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent><SelectGroup>
          <SelectItem value="none">暂不登记方案</SelectItem>
          {Object.entries(validationModes).map(([kind, label]) => <SelectItem key={kind} value={kind}>{label}</SelectItem>)}
        </SelectGroup></SelectContent>
      </Select>
      <FieldDescription id={`${field}-mode-help`}>锁定策略版本、参数和验证期。前向方案须在起始日前登记。</FieldDescription>
    </Field>
    {draft.mode ? <>
      <Field>
        <FieldLabel htmlFor={`${field}-strategy`}>固定策略版本</FieldLabel>
        <Select value={draft.strategy} onValueChange={(strategy) => onChange({ ...draft, strategy, parameters: "" })} disabled={disabled || !items.length}>
          <SelectTrigger id={`${field}-strategy`} className="w-full"><SelectValue placeholder="选择本人已登记版本" /></SelectTrigger>
          <SelectContent><SelectGroup>{items.map((item) => <SelectItem key={item.id} value={item.id}>
            {item.receipt.package.title} · {item.receipt.package.version}
          </SelectItem>)}</SelectGroup></SelectContent>
        </Select>
        {versions.isPending ? <LoadingState>正在读取策略版本</LoadingState> : null}
        {versions.isError ? <ApiErrorAlert error={versions.error} onRetry={() => void versions.refetch()} /> : null}
        {versions.isSuccess && !items.length ? <FieldDescription>请先在策略目录登记一个固定策略版本。</FieldDescription> : null}
        {versions.hasNextPage ? <Button type="button" variant="outline" size="sm" className="w-fit"
          disabled={disabled || versions.isFetching} onClick={() => void versions.fetchNextPage()}>加载更多策略版本</Button> : null}
      </Field>
      {draft.mode === "out_of_sample" ? <Field>
        <FieldLabel htmlFor={`${field}-training`}>训练截止日</FieldLabel>
        <DatePicker id={`${field}-training`} aria-label="训练截止日" value={draft.training}
          onChange={(training) => onChange({ ...draft, training })} disabled={disabled} />
        {invalidTraining ? <FieldError>训练截止日须早于验证起始日。</FieldError> : null}
      </Field> : null}
      <FieldGroup className="grid gap-3 sm:grid-cols-2">
        <Field><FieldLabel htmlFor={`${field}-start`}>验证起始日</FieldLabel>
          <DatePicker id={`${field}-start`} aria-label="验证起始日" value={draft.start}
            onChange={(start) => onChange({ ...draft, start })} disabled={disabled} /></Field>
        <Field><FieldLabel htmlFor={`${field}-end`}>验证结束日（不含）</FieldLabel>
          <DatePicker id={`${field}-end`} aria-label="验证结束日（不含）" value={draft.end}
            onChange={(end) => onChange({ ...draft, end })} disabled={disabled} />
          {invalidPeriod ? <FieldError>验证结束日须晚于起始日。</FieldError> : null}</Field>
      </FieldGroup>
      <p className="text-sm text-muted-foreground">当前归档回测可核对不超过七个自然日、三个交易会话的区间。</p>
      <Field>
        <FieldLabel htmlFor={`${field}-benchmark`}>简单对照基准</FieldLabel>
        <Textarea id={`${field}-benchmark`} value={draft.benchmark} disabled={disabled} rows={2} maxLength={1000}
          onChange={(event) => onChange({ ...draft, benchmark: event.target.value })} aria-describedby={`${field}-benchmark-help`} />
        <FieldDescription id={`${field}-benchmark-help`}>登记基准身份、收益口径和对齐方式，例如同会话的等权组合。</FieldDescription>
      </Field>
      <Field data-invalid={invalidParameters}>
        <FieldLabel htmlFor={`${field}-params`}>参数覆盖（可选）</FieldLabel>
        <Textarea id={`${field}-params`} value={draft.parameters} disabled={disabled} rows={2} maxLength={8192} aria-invalid={invalidParameters}
          onChange={(event) => onChange({ ...draft, parameters: event.target.value })}
          aria-describedby={invalidParameters ? `${field}-params-error` : `${field}-params-help`} />
        <FieldDescription id={`${field}-params-help`}>留空采用版本默认参数。覆盖值填写已声明参数的 JSON 对象。</FieldDescription>
        {invalidParameters ? <FieldError id={`${field}-params-error`}>请输入值为单一文本、数字、布尔值或 null 的 JSON 对象。</FieldError> : null}
      </Field>
    </> : null}
  </FieldGroup>;
}

export function ValidationPlanSummary({ plan }: { plan: FrozenPlan }) {
  return <dl className="grid gap-2 text-sm sm:grid-cols-2">
    <div><dt className="text-muted-foreground">验证方案</dt><dd>{validationModes[plan.mode]}</dd></div>
    <div><dt className="text-muted-foreground">验证期</dt><dd>{plan.start} 至 {plan.end}（不含）</dd></div>
    {plan.training_end ? <div><dt className="text-muted-foreground">训练截止日</dt><dd>{plan.training_end}</dd></div> : null}
    <div><dt className="text-muted-foreground">简单对照基准</dt><dd className="whitespace-pre-wrap break-words">{plan.benchmark}</dd></div>
    <div><dt className="text-muted-foreground">策略版本</dt><dd className="break-all">{plan.strategy_version_id}</dd></div>
    <div><dt className="text-muted-foreground">制品摘要</dt><dd className="break-all font-mono text-xs">{plan.artifact_id}</dd></div>
    <div><dt className="text-muted-foreground">参数摘要</dt><dd className="break-all font-mono text-xs">{plan.parameters_hash}</dd></div>
  </dl>;
}
