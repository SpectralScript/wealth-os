"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { ApiClientError } from "@/lib/api/core";
import {
  fetchStrategyDatasets,
  preflightStrategy,
  saveStrategyApplication,
  type StrategyDatasetOption,
  type StrategyDatasetSnapshot,
  type StrategyPlan,
  type StrategyPreflight,
} from "@/lib/api/strategy-applications";
import type { StrategyVersion } from "@/lib/api/strategy-versions";

import { StrategyApplicationRuns } from "./strategy-application-runs";
import { Pager } from "@/components/ui/cursor-pager";

type Session = { token: string; owner: string };

export function StrategyExecutionPanel({ token, owner, version, onClose }: Session & {
  version: StrategyVersion;
  onClose: () => void;
}) {
  const id = useId();
  const heading = useRef<HTMLDivElement>(null);
  useEffect(() => heading.current?.focus(), []);
  const client = useQueryClient();
  const [cursor, setCursor] = useState("");
  const [bindings, setBindings] = useState<Record<string, StrategyDatasetOption>>({});
  const [date, setDate] = useState("");
  const [time, setTime] = useState("12:00");
  const [seed, setSeed] = useState("0");
  const [overrides, setOverrides] = useState("");
  const [portfolio, setPortfolio] = useState("");
  const [inputError, setInputError] = useState<string | null>(null);
  const { package: manifest } = version.receipt;
  const datasets = useQuery({
    queryKey: ["strategy-datasets", owner, cursor],
    queryFn: ({ signal }) => fetchStrategyDatasets(token, cursor, signal),
    retry: false,
  });
  const preflight = useMutation({ mutationFn: (plan: StrategyPlan) => preflightStrategy(token, plan) });
  const submission = useMutation({
    mutationFn: (preview: StrategyPreflight) => saveStrategyApplication(token, preview),
    onSuccess: () => client.invalidateQueries({ queryKey: ["strategy-applications", owner] }),
  });
  const busy = preflight.isPending || submission.isPending;
  const preview = preflight.data;
  const submitConflict = submission.error instanceof ApiClientError && submission.error.status === 409;
  const hasDefaults = Object.keys(manifest.parameter_defaults).length > 0;

  function change(update: () => void) {
    update();
    setInputError(null);
    preflight.reset();
    submission.reset();
  }

  function runPreflight(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    preflight.reset();
    submission.reset();
    try {
      const bindingEntries = manifest.dataset_names.map((slot) => {
        const choice = bindings[slot];
        if (!choice) throw new Error(`请选择 Dataset 槽位 ${slot} 的固定数据。`);
        return [slot, { configuration_id: choice.id, dataset_id: choice.dataset_id }] as const;
      });
      if (!date || !time) throw new Error("请选择并填写 UTC 逻辑时间。");
      if (!/^\d+$/.test(seed) || Number(seed) > 2_147_483_647) {
        throw new Error("随机种子须为 0 至 2147483647 的整数。");
      }
      const parameterOverrides = parseObject(overrides, "参数覆盖");
      const portfolioInput = portfolio.trim() ? parseObject(portfolio, "组合快照") : null;
      if (portfolioInput && typeof portfolioInput.as_of !== "string") {
        throw new Error("组合快照须填写带时区的 as_of。");
      }
      setInputError(null);
      preflight.mutate({
        strategy_version_id: version.id,
        strategy_revision: version.revision,
        datasets: Object.fromEntries(bindingEntries),
        parameter_overrides: parameterOverrides,
        logical_time: `${date}T${time.length === 5 ? `${time}:00` : time}Z`,
        random_seed: Number(seed),
        portfolio: portfolioInput as StrategyPlan["portfolio"],
      });
    } catch (error) {
      setInputError(error instanceof Error ? error.message : "请核对计划输入。");
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-start justify-between gap-2">
        <CardTitle ref={heading} tabIndex={-1}>配置策略执行 · {manifest.title} {manifest.version}</CardTitle>
        <Button type="button" variant="outline" disabled={busy} onClick={onClose}>关闭执行配置</Button>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {datasets.isPending ? <LoadingState>正在读取固定 Dataset</LoadingState> : null}
        {datasets.isError ? <ApiErrorAlert error={datasets.error} onRetry={() => void datasets.refetch()} /> : null}
        {datasets.data && !datasets.data.items.length && !cursor ? (
          <EmptyState title="暂无已保存的 Dataset" action={
            <Button asChild variant="outline"><Link href="/data/assets?item=cn_a_daily_bars&feature=inputs">前往准备输入</Link></Button>
          }>先在数据管理中冻结并保存输入。</EmptyState>
        ) : null}
        {datasets.data && (datasets.data.items.length > 0 || Boolean(cursor)) ? (
          <form onSubmit={runPreflight} className="flex min-w-0 flex-col gap-4">
            <FieldGroup>
              {manifest.dataset_names.map((slot) => {
                const selected = bindings[slot];
                const candidates = datasets.data.items;
                const choices = selected && !candidates.some((item) => item.id === selected.id)
                  ? [selected, ...candidates] : candidates;
                return (
                  <Field key={slot}>
                    <FieldLabel htmlFor={`${id}-dataset-${slot}`}>Dataset 槽位 {slot}</FieldLabel>
                    <Select value={selected?.id ?? ""} disabled={busy} onValueChange={(value) => {
                      const choice = choices.find((item) => item.id === value);
                      if (choice) change(() => setBindings((current) => ({ ...current, [slot]: choice })));
                    }}>
                      <SelectTrigger id={`${id}-dataset-${slot}`} className="w-full">
                        <SelectValue placeholder="选择固定 Dataset" />
                      </SelectTrigger>
                      <SelectContent><SelectGroup>
                        {choices.map((item) => (
                          <SelectItem key={item.id} value={item.id}>{item.name} · {item.dataset_id.slice(7, 15)}</SelectItem>
                        ))}
                      </SelectGroup></SelectContent>
                    </Select>
                  </Field>
                );
              })}
              {cursor || datasets.data.next_cursor ? (
                <Pager cursor={cursor} next={datasets.data.next_cursor} onChange={setCursor} disabled={busy} />
              ) : null}
              <div className="grid min-w-0 gap-4 sm:grid-cols-3">
                <Field>
                  <FieldLabel htmlFor={`${id}-date`}>逻辑日期（UTC）</FieldLabel>
                  <DatePicker id={`${id}-date`} aria-label="逻辑日期（UTC）" value={date}
                    onChange={(value) => change(() => setDate(value))} disabled={busy} />
                </Field>
                <Field>
                  <FieldLabel htmlFor={`${id}-time`}>逻辑时刻（UTC）</FieldLabel>
                  <Input id={`${id}-time`} type="time" step="1" required value={time} disabled={busy}
                    onChange={(event) => change(() => setTime(event.target.value))} />
                </Field>
                <Field>
                  <FieldLabel htmlFor={`${id}-seed`}>随机种子</FieldLabel>
                  <Input id={`${id}-seed`} inputMode="numeric" maxLength={10} required value={seed} disabled={busy}
                    onChange={(event) => change(() => setSeed(event.target.value))} />
                </Field>
              </div>
              {hasDefaults ? (
                <Field>
                  <FieldLabel htmlFor={`${id}-overrides`}>参数覆盖（可选）</FieldLabel>
                  <FieldDescription id={`${id}-defaults`}>
                    使用 JSON 对象。默认值 {JSON.stringify(manifest.parameter_defaults)}
                  </FieldDescription>
                  <Textarea id={`${id}-overrides`} aria-describedby={`${id}-defaults`} placeholder="{}"
                    maxLength={8192} value={overrides} disabled={busy}
                    onChange={(event) => change(() => setOverrides(event.target.value))} />
                </Field>
              ) : null}
              <Field>
                <FieldLabel htmlFor={`${id}-portfolio`}>只读组合快照（可选）</FieldLabel>
                <FieldDescription id={`${id}-portfolio-help`}>
                  使用 JSON 对象，包含带时区的 as_of。positions、cash 的数量用十进制字符串，exposures 用数值。
                </FieldDescription>
                <Textarea id={`${id}-portfolio`} aria-describedby={`${id}-portfolio-help`}
                  maxLength={16384} value={portfolio} disabled={busy}
                  onChange={(event) => change(() => setPortfolio(event.target.value))} />
              </Field>
            </FieldGroup>
            <Button type="submit" className="w-fit" disabled={busy}>
              {preflight.isPending ? "正在预检" : "预检执行输入"}
            </Button>
          </form>
        ) : null}
        {inputError ? <ApiErrorAlert error={new Error(inputError)} /> : null}
        {preflight.isError ? <ApiErrorAlert error={preflight.error} /> : null}
        {preview ? (
          <>
            <StrategySnapshot result={preview} />
            {!submission.data ? (
              <Button className="w-fit" type="button" disabled={busy || submitConflict} onClick={() => submission.mutate(preview)}>
                {submission.isPending ? "正在保存申请" : "提交固定申请"}
              </Button>
            ) : <>
              <Alert>
                <AlertTitle>{submission.data.reused ? "已回读相同申请" : "已保存策略执行申请"}</AlertTitle>
                <AlertDescription>申请编号 {submission.data.id}</AlertDescription>
              </Alert>
              <StrategyApplicationRuns key={submission.data.id} token={token} owner={owner}
                application={submission.data} canDispatch />
            </>}
          </>
        ) : null}
        {submission.isError ? <ApiErrorAlert error={submission.error} /> : null}
      </CardContent>
    </Card>
  );
}

function parseObject(input: string, label: string): Record<string, unknown> {
  if (!input.trim()) return {};
  try {
    const value: unknown = JSON.parse(input);
    if (value && typeof value === "object" && !Array.isArray(value)) return value as Record<string, unknown>;
  } catch {
    throw new Error(`${label}须使用有效 JSON 对象。`);
  }
  throw new Error(`${label}须使用有效 JSON 对象。`);
}

export function StrategySnapshot({ result }: { result: StrategyPreflight }) {
  const { plan, snapshot } = result;
  const datasets = Object.entries(snapshot.datasets as Record<string, StrategyDatasetSnapshot>);
  return <section aria-label="策略执行固定输入" className="flex min-w-0 flex-col gap-4">
    <div>
      <h3 className="text-base font-semibold">计划配置</h3>
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        <Fact label="选定版本">{snapshot.receipt.package.title} · {snapshot.receipt.package.version} · 修订 {plan.strategy_revision}</Fact>
        <Fact label="请求覆盖">{JSON.stringify(plan.parameter_overrides ?? {})}</Fact>
      </dl>
    </div>
    <div>
      <h3 className="text-base font-semibold">本次固定快照</h3>
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        <Fact label="快照摘要">{result.snapshot_hash}</Fact>
        <Fact label="逻辑时间">{snapshot.logical_time}</Fact>
        <Fact label="生效参数">{JSON.stringify(snapshot.parameters)}</Fact>
        <Fact label="Runner 策略">{snapshot.policy.profile} · 种子 {snapshot.policy.random_seed}</Fact>
        <Fact label="制品编号">{snapshot.artifact_id}</Fact>
        <Fact label="入口及代码摘要">{snapshot.receipt.package.entry} · {snapshot.receipt.package.source_hash}</Fact>
        <Fact label="源码环境">{snapshot.receipt.source_identity}</Fact>
        <Fact label="技术引用">{snapshot.receipt.reference.reference_hash}</Fact>
        {snapshot.model_binding ? <>
          <Fact label="模型采用决定">{snapshot.model_binding.decision_id}</Fact>
          <Fact label="固定模型摘要">{snapshot.model_binding.model_hash}</Fact>
          <Fact label="固定预测摘要">{snapshot.model_binding.prediction_hash}</Fact>
        </> : null}
      </dl>
    </div>
    {datasets.map(([slot, item]) => (
      <div key={slot}>
        <h4 className="text-sm font-semibold">Dataset · {slot}</h4>
        <dl className="grid gap-2 text-sm sm:grid-cols-2">
          <Fact label="固定数据">{item.name} · {item.dataset_id}</Fact>
          <Fact label="技术快照">{item.snapshot_id}</Fact>
          <Fact label="可知时点">{item.as_of}</Fact>
          <Fact label="日期范围">{item.start} 至 {item.end}（不含结束日）</Fact>
          <Fact label="输入配置摘要">{item.configuration_hash}</Fact>
          <Fact label="精确来源">
            <ul className="flex flex-col gap-1">
              {item.input_versions.map((source) => (
                <li key={source.data_name}>{source.data_name} · {source.version_id}</li>
              ))}
            </ul>
          </Fact>
        </dl>
      </div>
    ))}
    <div>
      <h4 className="text-sm font-semibold">只读组合快照</h4>
      {snapshot.portfolio ? <dl className="grid gap-2 text-sm sm:grid-cols-2">
        <Fact label="组合时点">{snapshot.portfolio.as_of}</Fact>
        <Fact label="组合视图摘要">{snapshot.portfolio.view_hash}</Fact>
        <Fact label="持仓数量">{JSON.stringify(snapshot.portfolio.positions)}</Fact>
        <Fact label="现金">{JSON.stringify(snapshot.portfolio.cash)}</Fact>
        <Fact label="暴露摘要">{JSON.stringify(snapshot.portfolio.exposures)}</Fact>
      </dl> : <p className="text-sm text-muted-foreground">本次使用无组合上下文。</p>}
    </div>
  </section>;
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return <div className="min-w-0">
    <dt className="text-muted-foreground">{label}</dt>
    <dd className="break-all">{children}</dd>
  </div>;
}
