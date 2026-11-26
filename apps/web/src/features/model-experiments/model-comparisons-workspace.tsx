import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useId, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  COMPARISONS_PATH, fetchComparison, fetchComparisonRuns, fetchComparisons,
  previewComparison, saveComparison, type ComparisonPreview, type ComparisonRun,
} from "@/lib/api/model-comparisons";
import { EXPERIMENTS_PATH } from "@/lib/api/model-experiments";

import { ComparisonEvidence } from "./comparison-evidence";

type WorkspaceProps = { token: string; owner: string; canManage: boolean };

function RunPicker({ label, value, excluded, items, onChange, busy }: {
  label: string; value: string; excluded: string; items: ComparisonRun[];
  onChange: (id: string) => void; busy: boolean;
}) {
  const id = useId();
  return (
    <Field className="min-w-0">
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Select value={value} onValueChange={onChange} disabled={busy}>
        <SelectTrigger id={id} className="w-full"><SelectValue placeholder="选择开发验证" /></SelectTrigger>
        <SelectContent><SelectGroup>
          {value && !items.some((item) => item.run_id === value) ? (
            <SelectItem value={value}>验证 {value.slice(0, 8)}</SelectItem>
          ) : null}
          {items.map((item) => (
            <SelectItem key={item.run_id} value={item.run_id} disabled={item.run_id === excluded}>
              {item.experiment_name} · α {item.alpha} · {item.run_id.slice(0, 8)}
            </SelectItem>
          ))}
        </SelectGroup></SelectContent>
      </Select>
    </Field>
  );
}

export function ModelComparisonsWorkspace(props: WorkspaceProps) {
  const params = useSearchParams();
  const selected = params.get("comparisonId") ?? "";
  const initial = params.get("baselineRunId") ?? "";
  return (
    <>
      <Button asChild className="self-start" variant="outline">
        <Link href={selected ? COMPARISONS_PATH : EXPERIMENTS_PATH}>{selected ? "返回试验比较" : "返回模型实验"}</Link>
      </Button>
      {selected ? <SavedComparison token={props.token} owner={props.owner} id={selected} /> : (
        <ComparisonForm key={initial} {...props} initial={initial} />
      )}
    </>
  );
}

function SavedComparison({ token, owner, id }: { token: string; owner: string; id: string }) {
  const query = useQuery({
    queryKey: ["model-comparison", owner, id],
    queryFn: ({ signal }) => fetchComparison(token, id, signal),
    retry: false,
  });
  if (query.isPending) return <LoadingState>正在核对已保存的验证引用</LoadingState>;
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  return <ComparisonEvidence value={query.data} />;
}

function ComparisonForm({ token, owner, canManage, initial }: WorkspaceProps & { initial: string }) {
  const router = useRouter();
  const client = useQueryClient();
  const [baseline, selectBaseline] = useState(initial);
  const [candidate, selectCandidate] = useState("");
  const [runsCursor, setRunsCursor] = useState("");
  const [historyCursor, setHistoryCursor] = useState("");
  const historyKey = ["model-comparisons", owner];
  const runs = useQuery({
    queryKey: ["model-comparison-runs", owner, runsCursor],
    queryFn: ({ signal }) => fetchComparisonRuns(token, runsCursor, signal),
    placeholderData: keepPreviousData, retry: false,
  });
  const history = useQuery({
    queryKey: [...historyKey, historyCursor],
    queryFn: ({ signal }) => fetchComparisons(token, historyCursor, signal),
    retry: false,
  });
  const preview = useMutation({
    mutationFn: () => previewComparison(token, {
      baseline_validation_id: baseline, candidate_validation_id: candidate,
    }),
  });
  const save = useMutation({
    mutationFn: (value: ComparisonPreview) => saveComparison(token, value),
    onSuccess: (value) => {
      void client.invalidateQueries({ queryKey: historyKey });
      router.push(`${COMPARISONS_PATH}&comparisonId=${value.id}`);
    },
  });
  const busy = preview.isPending || save.isPending;

  function change(set: (id: string) => void, id: string) {
    preview.reset();
    save.reset();
    set(id);
  }

  return (
    <>
      <Card>
        <CardHeader><CardTitle>试验比较</CardTitle></CardHeader>
        <CardContent className="flex min-w-0 flex-col gap-4">
          {runs.isPending ? <LoadingState>正在读取可比较的验证运行</LoadingState> : null}
          {runs.isError ? <ApiErrorAlert error={runs.error} onRetry={() => void runs.refetch()} /> : null}
          {runs.data && !runs.data.items.length && !runsCursor ? (
            <EmptyState title="暂无可比较的验证运行" action={<Button asChild variant="outline"><Link href={EXPERIMENTS_PATH}>查看模型实验</Link></Button>}>
              完成两次开发验证后即可对照。
            </EmptyState>
          ) : null}
          {runs.data && (runs.data.items.length > 0 || runsCursor) ? (
            <form className="flex min-w-0 flex-col items-start gap-4" onSubmit={(event) => {
              event.preventDefault();
              if (busy || !baseline || !candidate || baseline === candidate) return;
              save.reset();
              preview.mutate();
            }}>
              <FieldGroup className="grid w-full min-w-0 gap-4 sm:grid-cols-2">
                <RunPicker label="基线验证" value={baseline} excluded={candidate} items={runs.data.items} onChange={(id) => change(selectBaseline, id)} busy={busy} />
                <RunPicker label="候选验证" value={candidate} excluded={baseline} items={runs.data.items} onChange={(id) => change(selectCandidate, id)} busy={busy} />
              </FieldGroup>
              <FieldDescription>每次对照一条基线和一条候选。保存后可从历史回读两条固定引用。</FieldDescription>
              {runsCursor || runs.data.next_cursor ? (
                <Pager cursor={runsCursor} next={runs.data.next_cursor} onChange={setRunsCursor} disabled={busy || runs.isFetching} />
              ) : null}
              <Button type="submit" disabled={busy || !baseline || !candidate || baseline === candidate}>
                {preview.isPending ? "正在核对…" : "核对比较口径"}
              </Button>
            </form>
          ) : null}
          {preview.isError ? <ApiErrorAlert error={preview.error} onRetry={() => preview.mutate()} /> : null}
        </CardContent>
      </Card>
      {preview.data ? (
        <>
          <ComparisonEvidence value={preview.data} />
          {canManage ? <Button className="self-start" disabled={busy} onClick={() => save.mutate(preview.data)}>
            {save.isPending ? "正在保存…" : "保存比较记录"}
          </Button> : null}
          {save.isError ? <ApiErrorAlert error={save.error} /> : null}
        </>
      ) : null}
      <Card>
        <CardHeader><CardTitle>比较历史</CardTitle></CardHeader>
        <CardContent className="flex min-w-0 flex-col gap-3">
          {history.isPending ? <LoadingState>正在读取比较历史</LoadingState> : null}
          {history.isError ? <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} /> : null}
          {history.data ? (
            <>
              {history.data.items.length ? <ul className="divide-y divide-border">
                {history.data.items.map((item) => <li key={item.id} className="py-2">
                  <Link className="text-sm underline underline-offset-4" href={`${COMPARISONS_PATH}&comparisonId=${item.id}`}>
                    {item.created_at.slice(0, 10)} · {item.baseline_validation_id.slice(0, 8)} 与 {item.candidate_validation_id.slice(0, 8)}
                  </Link>
                </li>)}
              </ul> : <EmptyState title="暂无比较记录">已保存的对照会显示在这里。</EmptyState>}
              {historyCursor || history.data.next_cursor ? <Pager cursor={historyCursor} next={history.data.next_cursor} onChange={setHistoryCursor} /> : null}
            </>
          ) : null}
        </CardContent>
      </Card>
    </>
  );
}
