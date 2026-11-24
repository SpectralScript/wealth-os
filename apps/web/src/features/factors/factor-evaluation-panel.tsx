"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { useRef, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Fact, failureMessage, RunPhase } from "@/features/program-runs/run-presenters";
import { ApiClientError } from "@/lib/api/core";
import { DataPlatformClient } from "@/lib/api/data-platform";
import { fetchRunDetail, readRunResult } from "@/lib/api/program-runs";
import { factorResultContract } from "@/types/program-run";

import { FactorDiagnostics } from "./factor-diagnostics";
import { FactorEvaluationExport } from "./factor-export-button";
import { FactorEvaluationFacts } from "./factor-evaluation-facts";
import { factorComparisonHref } from "@/lib/api/factor-comparisons";

import { FactorReadError } from "./factor-read-error";

const periods = ["1", "5"] as const;

export function FactorEvaluationPanel({ token, owner, factor, configuration, active }: {
  token: string; owner: string; factor: string; configuration: string; active: boolean;
}) {
  const client = new DataPlatformClient(token);
  const [horizon, setHorizon] = useState("1");
  const [direction, setDirection] = useState("1");
  const request = useRef<{ fingerprint: string; key: string } | null>(null);
  const selected = useQuery({
    queryKey: ["factor-evaluation-configuration", owner, configuration],
    queryFn: ({ signal }) => client.getInputConfiguration(configuration, signal),
    enabled: active && Boolean(configuration),
    staleTime: 0,
    retry: false,
  });
  const submit = useMutation({
    mutationFn: ({ key }: { fingerprint: string; key: string }) =>
      client.submitFactorEvaluation(configuration, { factor, horizon: horizon === "5" ? 5 : 1, direction: direction === "-1" ? -1 : 1 }, key),
  });
  const dataset = selected.data?.dataset;
  const label = `forward_adjusted_return_${horizon}d`;
  const blocked = selected.data && (
    !dataset ? "请先在输入配置中保存固定 Dataset。" :
    selected.data.snapshot.selection.universe !== "explicit" || dataset.symbols.length !== 2
      ? "本轮仅支持二证券的显式股票池。" :
    !dataset.features.includes(factor) ? "该 Dataset 未包含当前因子。" :
    !dataset.labels.includes(label) ? "该 Dataset 未包含所选周期的复权远期收益标签。" :
    null
  );
  const fingerprint = [configuration, dataset?.dataset_id, factor, horizon, direction].join("|");
  const submitted = submit.variables?.fingerprint === fingerprint ? submit.data : undefined;

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">固定评估</h3>
        <Button asChild variant="link" className="h-auto px-0">
          <Link href="/tasks/runs?operation=factor.evaluate&status=SUCCEEDED">查看已保存评估</Link>
        </Button>
      </div>
      <form className="flex min-w-0 flex-col gap-4" onSubmit={(event) => {
        event.preventDefault();
        if (!dataset || blocked || selected.isError || submit.isPending) return;
        if (request.current?.fingerprint !== fingerprint) {
          request.current = { fingerprint, key: `factor:${crypto.randomUUID()}` };
        }
        submit.mutate(request.current);
      }}>
        <FieldGroup className="grid gap-4 sm:grid-cols-2">
          <Field>
            <FieldLabel htmlFor="factor-horizon">复权收益周期</FieldLabel>
            <Select value={horizon} onValueChange={setHorizon} disabled={submit.isPending}>
              <SelectTrigger id="factor-horizon" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{periods.map((period) => <SelectItem key={period} value={period}>{period} 个交易日</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field>
            <FieldLabel htmlFor="factor-direction">因子方向</FieldLabel>
            <Select value={direction} onValueChange={setDirection} disabled={submit.isPending}>
              <SelectTrigger id="factor-direction" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup><SelectItem value="1">正向</SelectItem><SelectItem value="-1">反向</SelectItem></SelectGroup></SelectContent>
            </Select>
          </Field>
        </FieldGroup>
        {selected.isFetching ? <LoadingState>正在核对固定 Dataset</LoadingState> : null}
        {selected.isError ? <FactorReadError error={selected.error} retry={() => void selected.refetch()} /> : null}
        {dataset ? (
          <dl className="grid gap-3 sm:grid-cols-2">
            <Fact label="固定证券">{dataset.symbols.join("、")}</Fact>
            <Fact label="样本区间（左闭右开）">{dataset.start} 至 {dataset.end}</Fact>
            <Fact label="分组数">2</Fact>
            <Fact label="历史口径">{dataset.history_mode === "current_restated" ? "当前重述" : dataset.history_mode}</Fact>
          </dl>
        ) : null}
        {blocked ? <Alert><AlertTitle>当前输入不可提交</AlertTitle><AlertDescription>{blocked}</AlertDescription></Alert> : null}
        <Button type="submit" className="w-fit" disabled={!dataset || Boolean(blocked) || selected.isError || selected.isFetching || submit.isPending}>
          {submit.isPending ? "提交中…" : "提交固定评估"}
        </Button>
        {submit.isError && submit.variables.fingerprint === fingerprint ? (
          <Alert variant="destructive">
            <AlertTitle>固定评估提交失败</AlertTitle>
            <AlertDescription>
              <p>{submit.error instanceof ApiClientError ? submit.error.serverMessage : "提交暂时无法确认。"}</p>
              {!(submit.error instanceof ApiClientError) || submit.error.retryable ? (
                <Button type="button" variant="outline" onClick={() => submit.mutate(submit.variables)}>重新提交</Button>
              ) : null}
            </AlertDescription>
          </Alert>
        ) : null}
      </form>
      {submitted ? <EvaluationRun key={submitted.run_id} token={token} owner={owner} runId={submitted.run_id} reused={submitted.reused} /> : null}
    </div>
  );
}

function EvaluationRun({ token, owner, runId, reused }: { token: string; owner: string; runId: string; reused: boolean }) {
  const run = useQuery({
    queryKey: ["factor-evaluation-run", owner, runId],
    queryFn: ({ signal }) => fetchRunDetail(token, runId, signal),
    refetchInterval: ({ state }) =>
      state.status !== "error" && (!state.data || ["QUEUED", "RUNNING"].includes(state.data.summary.status)) ? 1500 : false,
    retry: false,
  });
  const saved = useQuery({
    queryKey: ["factor-evaluation-result", owner, runId],
    queryFn: async ({ signal }) => {
      const result = await readRunResult(token, runId, signal);
      if (result.contract !== factorResultContract) throw new Error("长期结果契约不匹配。");
      return result;
    },
    enabled: run.data?.summary.status === "SUCCEEDED",
    retry: false,
  });
  const summary = run.data?.summary;
  return (
    <section aria-label="固定评估运行" className="flex min-w-0 flex-col gap-3 border-t pt-4">
      <div role="status" className="flex flex-wrap items-center gap-2">
        {summary ? <RunPhase phase={summary.phase} /> : "已登记运行"}
        {reused ? <span className="text-sm text-muted-foreground">已复用同一请求</span> : null}
      </div>
      <Button asChild variant="link" className="h-auto w-fit px-0"><Link href={`/tasks/runs?runId=${encodeURIComponent(runId)}#run-detail`}>查看运行与实际输入</Link></Button>
      {run.isError ? <FactorReadError error={run.error} retry={() => void run.refetch()} /> : null}
      {summary?.failure_code ? <Alert variant="destructive"><AlertTitle>评估未完成</AlertTitle><AlertDescription>{failureMessage(summary.failure_code)}</AlertDescription></Alert> : null}
      {saved.isFetching ? <LoadingState>正在回读已保存结果</LoadingState> : null}
      {saved.isError ? <FactorReadError error={saved.error} retry={() => void saved.refetch()} /> : null}
      {saved.data && !saved.isError ? (
        <>
          <h3 className="font-medium">已回读固定结果</h3>
          <div className="flex flex-wrap items-start gap-2">
            <Button asChild variant="outline" size="sm"><Link href={factorComparisonHref(runId)}>用于比较</Link></Button>
            <FactorEvaluationExport token={token} runId={runId} saved={saved.data} />
          </div>
          <FactorEvaluationFacts result={saved.data.result} />
          <FactorDiagnostics saved={saved.data} />
        </>
      ) : null}
    </section>
  );
}
