"use client";

import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { Pager } from "@/components/ui/cursor-pager";
import { ApiClientError } from "@/lib/api/core";
import {
  fetchExperimentDatasets,
  preflightExperiment,
  saveExperiment,
  type ExperimentDataset,
  type ExperimentPlan,
  type ExperimentPreview,
} from "@/lib/api/model-experiments";

import { predictionLabelName, type PredictionTask } from "@/lib/api/prediction-research";

import { ExperimentReceipt } from "./experiment-receipt";

const labelCode = "forward_adjusted_return_1d";
const windows = [
  { name: "training_sessions", label: "训练会话", min: 1, max: 31, initial: 2 },
  { name: "validation_sessions", label: "验证会话", min: 1, max: 31, initial: 1 },
  { name: "test_sessions", label: "锁定测试会话", min: 1, max: 31, initial: 1 },
  { name: "purge_sessions", label: "边界清除会话", min: 0, max: 10, initial: 1 },
  { name: "embargo_sessions", label: "隔离会话", min: 0, max: 10, initial: 1 },
] as const;

export function ExperimentForm({ token, owner, onSaved, task }: {
  token: string;
  owner: string;
  onSaved: (id: string) => void;
  task?: PredictionTask;
}) {
  const id = useId();
  const [cursor, setCursor] = useState("");
  const [dataset, setDataset] = useState<ExperimentDataset>();
  const [label, setLabel] = useState("");
  const datasets = useQuery({
    queryKey: ["model-experiment-datasets", owner, cursor],
    queryFn: ({ signal }) => fetchExperimentDatasets(token, cursor, signal),
    placeholderData: keepPreviousData,
    retry: false,
  });
  const preflight = useMutation({ mutationFn: (plan: ExperimentPlan) => preflightExperiment(token, plan) });
  const submission = useMutation({
    mutationFn: (preview: ExperimentPreview) => saveExperiment(token, preview),
    onSuccess: (result) => onSaved(result.id),
    onError: (error) => {
      if (error instanceof ApiClientError && error.status === 409) preflight.reset();
    },
  });
  const busy = preflight.isPending || submission.isPending;
  const items = datasets.data?.items ?? [];
  const available = dataset && !items.some((item) => item.id === dataset.id) ? [dataset, ...items] : items;
  const labels = (task?.labels ?? [labelCode]).filter((item) => dataset?.labels.includes(item));
  const horizon = Number(/_(\d+)d$/.exec(label)?.[1] ?? 1);

  function resetPreview() {
    preflight.reset();
    submission.reset();
  }

  function check(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !dataset || !labels.includes(label)) return;
    const values = new FormData(event.currentTarget);
    resetPreview();
    preflight.mutate({
      dataset: { configuration_id: dataset.id, dataset_id: dataset.dataset_id },
      label,
      ...(task ? { prediction_task_id: task.task_id } : {}),
      algorithm: "ridge",
      name: String(values.get("name")),
      objective: String(values.get("objective")),
      parameters: { alpha: Number(values.get("alpha")), fit_intercept: values.has("fit_intercept") },
      random_seed: Number(values.get("random_seed")),
      windows: {
        training_sessions: Number(values.get("training_sessions")),
        validation_sessions: Number(values.get("validation_sessions")),
        test_sessions: Number(values.get("test_sessions")),
        purge_sessions: Number(values.get("purge_sessions")),
        embargo_sessions: Number(values.get("embargo_sessions")),
      },
    });
  }

  return (
    <>
      <Card>
        <CardHeader><CardTitle>{task ? `${task.name} · 基线实验` : "新建模型实验"}</CardTitle></CardHeader>
        <CardContent>
          {datasets.isPending ? <LoadingState>正在读取锁定的数据集</LoadingState> : null}
          {datasets.isError ? <ApiErrorAlert error={datasets.error} onRetry={() => void datasets.refetch()} /> : null}
          {datasets.data && !available.length && !cursor ? (
            <EmptyState title="暂无可选的锁定的数据集" action={
              <Button asChild variant="outline"><Link href="/data/assets?item=cn_a_daily_bars&feature=inputs">前往准备输入</Link></Button>
            }>先在数据管理中冻结并生成数据集。</EmptyState>
          ) : null}
          {datasets.data && (available.length > 0 || cursor) ? (
            <form onSubmit={check} onChange={resetPreview}>
              <fieldset disabled={busy} className="flex min-w-0 flex-col gap-5" aria-busy={busy}>
                <FieldGroup className="grid min-w-0 gap-4 sm:grid-cols-2">
                  <Field className="min-w-0">
                    <FieldLabel htmlFor={`${id}-dataset`}>锁定的数据集</FieldLabel>
                    <Select value={dataset?.id ?? ""} disabled={busy} onValueChange={(value) => {
                      setDataset(available.find((item) => item.id === value));
                      setLabel("");
                      resetPreview();
                    }}>
                      <SelectTrigger id={`${id}-dataset`} className="w-full"><SelectValue placeholder="选择锁定的数据集" /></SelectTrigger>
                      <SelectContent><SelectGroup>
                        {available.map((item) => (
                          <SelectItem key={item.id} value={item.id}>{item.name} · {item.dataset_id.slice(7, 15)}</SelectItem>
                        ))}
                      </SelectGroup></SelectContent>
                    </Select>
                    {cursor || datasets.data.next_cursor ? (
                      <Pager cursor={cursor} next={datasets.data.next_cursor} onChange={setCursor} disabled={busy || datasets.isPlaceholderData} />
                    ) : null}
                  </Field>
                  <Field className="min-w-0">
                    <FieldLabel htmlFor={`${id}-label`}>训练标签</FieldLabel>
                    <Select value={label} onValueChange={(value) => { setLabel(value); resetPreview(); }} disabled={!labels.length || busy}>
                      <SelectTrigger id={`${id}-label`} className="w-full" aria-describedby={`${id}-label-help`}>
                        <SelectValue placeholder="选择训练标签" />
                      </SelectTrigger>
                      <SelectContent><SelectGroup>
                        {labels.map((item) => <SelectItem key={item} value={item}>{predictionLabelName(item)}</SelectItem>)}
                      </SelectGroup></SelectContent>
                    </Select>
                    <FieldDescription id={`${id}-label-help`}>{dataset && !labels.length
                      ? "所选数据集缺少与该任务匹配的标签，请更换数据集。"
                      : "标签来自已锁定的数据集。"}</FieldDescription>
                  </Field>
                  <Field className="sm:col-span-2">
                    <FieldLabel htmlFor={`${id}-name`}>实验名称</FieldLabel>
                    <Input id={`${id}-name`} name="name" required maxLength={100} />
                  </Field>
                  <Field className="sm:col-span-2">
                    <FieldLabel htmlFor={`${id}-objective`}>研究目的</FieldLabel>
                    <Textarea id={`${id}-objective`} name="objective" required maxLength={1000} />
                  </Field>
                </FieldGroup>
                <section aria-labelledby={`${id}-model`} className="flex flex-col gap-3">
                  <h3 id={`${id}-model`} className="font-medium">岭回归模型（Ridge）</h3>
                  <FieldGroup className="grid gap-4 sm:grid-cols-2">
                    <Field>
                      <FieldLabel htmlFor={`${id}-alpha`}>正则化系数 α</FieldLabel>
                      <Input id={`${id}-alpha`} name="alpha" type="number" step="any" defaultValue="1" required />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor={`${id}-seed`}>随机种子</FieldLabel>
                      <Input id={`${id}-seed`} name="random_seed" type="number" min={0} max={2147483647} defaultValue="0" required />
                    </Field>
                    <Field orientation="horizontal">
                      <Checkbox defaultChecked id={`${id}-intercept`} name="fit_intercept" />
                      <FieldLabel htmlFor={`${id}-intercept`}>拟合截距</FieldLabel>
                    </Field>
                  </FieldGroup>
                </section>
                <section aria-labelledby={`${id}-windows`} className="flex flex-col gap-3">
                  <h3 id={`${id}-windows`} className="font-medium">时间切分</h3>
                  <FieldGroup className="grid gap-4 sm:grid-cols-3">
                    {windows.map((window) => (
                      <Field key={window.name}>
                        <FieldLabel htmlFor={`${id}-${window.name}`}>{window.label}</FieldLabel>
                        <Input
                          key={window.name === "training_sessions" ? label : window.name}
                          id={`${id}-${window.name}`} name={window.name} type="number" min={window.min}
                          max={task && window.name === "training_sessions" ? 252 : window.max}
                          defaultValue={task && window.name === "training_sessions" ? Math.max(20, 2 * horizon) : window.initial}
                          required
                        />
                      </Field>
                    ))}
                  </FieldGroup>
                </section>
                <Button className="self-start" type="submit" disabled={!label || busy}>
                  {preflight.isPending ? "正在预检…" : "预检时间切分"}
                </Button>
              </fieldset>
            </form>
          ) : null}
          {preflight.error ? <div className="mt-4"><ApiErrorAlert error={preflight.error} /></div> : null}
          {submission.error ? <div className="mt-4"><ApiErrorAlert error={submission.error} /></div> : null}
        </CardContent>
      </Card>
      {preflight.data ? (
        <div className="flex min-w-0 flex-col gap-3">
          <ExperimentReceipt snapshot={preflight.data} />
          <Button className="self-start" type="button" disabled={busy} onClick={() => submission.mutate(preflight.data)}>
            {submission.isPending ? "正在保存…" : "保存实验规格"}
          </Button>
        </div>
      ) : null}
      {submission.isSuccess ? <Alert><AlertDescription>已保存实验规格。</AlertDescription></Alert> : null}
    </>
  );
}
