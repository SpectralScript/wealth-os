"use client";

import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { type FormEvent, useId, useState } from "react";

import { Fact } from "@/components/ui/fact-grid";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { ApiClientError } from "@/lib/api/core";
import { fetchRuns } from "@/lib/api/program-runs";
import { fetchStrategyComparison, saveStrategyReview, type StrategyComparisonRead, type StrategyReviewRead, type StrategyReviewSave } from "@/lib/api/strategy-comparison";
import { formatChinaDateTime } from "@/lib/time";

const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;
const dispositions = { adopt: "采用", reject: "拒绝", watch: "待观察" } as const;
const money = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 4 });

export function StrategyComparison({ token, owner, baseline }: { token: string; owner: string; baseline: string }) {
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const [selecting, setSelecting] = useState(false);
  const raw = params.get("compareVariant");
  const variant = raw && uuid.test(raw) && raw !== baseline ? raw : null;
  const queryKey = ["strategy-comparison", owner, baseline, variant];
  const comparison = useQuery({
    queryKey,
    queryFn: ({ signal }) => fetchStrategyComparison(token, baseline, variant!, signal),
    enabled: Boolean(variant),
    retry: false,
    gcTime: 0,
  });
  function choose(next: string) {
    const search = new URLSearchParams(params.toString());
    search.set("runId", baseline);
    search.set("compareVariant", next);
    router.push(`/tasks/runs?${search.toString()}#strategy-comparison`, { scroll: false });
    setSelecting(false);
  }
  function saved(review: StrategyReviewRead) {
    queryClient.setQueryData<StrategyComparisonRead>(queryKey, (current) =>
      current ? { ...current, review, review_revision: review.revision } : current);
  }

  return (
    <Card id="strategy-comparison" className="scroll-mt-48">
      <CardHeader>
        <CardTitle>策略比较与人工复核</CardTitle>
        <CardDescription>当前固定回测作为基线。请选择本人另一份已保存的回测作为对照。</CardDescription>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {selecting ? <VariantPicker token={token} owner={owner} baseline={baseline}
          onChoose={choose} onClose={() => setSelecting(false)} />
          : <Button variant="outline" className="w-fit" onClick={() => setSelecting(true)}>
            {variant ? "更换对照回测" : "选择对照回测"}
          </Button>}
        {variant && comparison.isPending ? <LoadingState>正在验真并核对固定比较条件…</LoadingState> : null}
        {variant && comparison.isError ? <ApiErrorAlert error={comparison.error} onRetry={() => void comparison.refetch()} /> : null}
        {variant && comparison.data ? (
          <ComparisonReport
            key={`${comparison.data.comparison_hash}-${comparison.data.review_revision}`}
            result={comparison.data}
            token={token}
            onSaved={saved}
            refresh={() => void comparison.refetch()}
            refreshing={comparison.isFetching}
          />
        ) : null}
        {raw && !variant ? <Alert><AlertTitle>请选择另一份回测结果</AlertTitle></Alert> : null}
      </CardContent>
    </Card>
  );
}

function VariantPicker({ token, owner, baseline, onChoose, onClose }: {
  token: string; owner: string; baseline: string; onChoose: (id: string) => void; onClose: () => void;
}) {
  const id = useId();
  const [choice, setChoice] = useState("");
  const runs = useInfiniteQuery({
    queryKey: ["strategy-comparison-runs", owner],
    queryFn: ({ pageParam, signal }) => fetchRuns(token, "SUCCEEDED", pageParam ?? undefined, signal, "backtest.fixed"),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    retry: false,
    gcTime: 0,
  });
  const candidates = runs.data?.pages.flatMap((page) => page.items)
    .filter((run) => run.has_result && run.run_id !== baseline) ?? [];

  return (
    <form aria-label="对照回测选择" className="flex min-w-0 flex-col gap-3" onSubmit={(event) => {
      event.preventDefault();
      if (choice) onChoose(choice);
    }}>
      {runs.isPending ? <LoadingState>正在读取本人固定回测…</LoadingState> : null}
      {runs.isError ? <ApiErrorAlert error={runs.error} onRetry={() => void runs.refetch()} /> : null}
      {runs.isSuccess && !candidates.length && !runs.hasNextPage ? (
        <EmptyState title="暂无其他已保存回测">完成并保存另一次固定回测后即可比较。</EmptyState>
      ) : null}
      {candidates.length ? <FieldGroup>
        <Field>
          <FieldLabel htmlFor={`${id}-variant`}>对照回测</FieldLabel>
          <Select value={choice} onValueChange={setChoice}>
            <SelectTrigger id={`${id}-variant`} className="max-w-full [&>span]:truncate">
              <SelectValue placeholder="选择本人已保存的固定回测" />
            </SelectTrigger>
            <SelectContent className="max-w-[calc(100vw-3rem)]"><SelectGroup>
              {candidates.map((run) => (
                <SelectItem key={run.run_id} value={run.run_id}>
                  {run.fixed_strategy ? `${run.fixed_strategy.name} · ${run.fixed_strategy.version} · ` : ""}
                  {formatChinaDateTime(run.created_at)} · {run.run_id.slice(0, 8)}
                </SelectItem>
              ))}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
      </FieldGroup> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!choice}>核对可比性</Button>
        {runs.hasNextPage ? <Button type="button" variant="outline" disabled={runs.isFetchingNextPage}
          onClick={() => void runs.fetchNextPage()}>载入更多回测</Button> : null}
        <Button type="button" variant="ghost" onClick={onClose}>收起选择</Button>
      </div>
    </form>
  );
}

function ComparisonReport({ result, token, onSaved, refresh, refreshing }: {
  result: StrategyComparisonRead; token: string;
  onSaved: (review: StrategyReviewRead) => void; refresh: () => void; refreshing: boolean;
}) {
  const differences = result.conditions.filter((condition) => !condition.matches);
  return (
    <section aria-label="固定策略比较" className="flex min-w-0 flex-col gap-4">
      <div className="grid min-w-0 gap-3 sm:grid-cols-2">
        <ComparisonSide label="基线" side={result.baseline} />
        <ComparisonSide label="对照" side={result.variant} />
      </div>
      {!result.comparable ? (
        <>
          <Alert><AlertTitle>两份回测的条件不一致</AlertTitle>
            <AlertDescription>请核对差异，并使用一致的研究条件选择对照回测。</AlertDescription>
          </Alert>
          <ConditionTable rows={differences} />
        </>
      ) : (
        <>
          <Badge className="w-fit">固定条件可比</Badge>
          <p className="text-xs text-muted-foreground">两次回测均未绑定基准。金额单位为人民币元。</p>
          {result.baseline_metrics && result.variant_metrics ? (
            <MetricTable baseline={result.baseline_metrics} variant={result.variant_metrics} />
          ) : null}
          {result.relative_returns ? <section className="flex flex-col gap-2" aria-label="逐日净收益对照">
            <h4 className="text-sm font-medium">逐日净收益对照</h4>
            <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Fact label="基线日均净收益">{percentage.format(Number(result.relative_returns.mean_baseline_return))}</Fact>
              <Fact label="对照日均净收益">{percentage.format(Number(result.relative_returns.mean_net_return))}</Fact>
              <Fact label="相对基线日均净收益差">{percentage.format(Number(result.relative_returns.mean_excess_return))}</Fact>
              <Fact label="对齐会话">{result.relative_returns.observations}</Fact>
            </dl>
          </section> : null}
          <details className="min-w-0">
            <summary className="w-fit cursor-pointer text-sm">查看固定条件</summary>
            <ConditionTable rows={result.conditions} />
          </details>
          {result.review ? (
            <Alert>
              <AlertTitle>已保存 · {dispositions[result.review.decision]}</AlertTitle>
              <AlertDescription className="break-words">
                <p>{result.review.reason}</p>
                <p className="text-xs text-muted-foreground">
                  第 {result.review.revision} 版 · {formatChinaDateTime(result.review.updated_at)}
                </p>
              </AlertDescription>
            </Alert>
          ) : null}
          {result.can_review ? <ReviewForm result={result} token={token} onSaved={onSaved} refresh={refresh} refreshing={refreshing} />
            : <p className="text-sm text-muted-foreground">人工复核需要研究执行权限。</p>}
        </>
      )}
    </section>
  );
}

function ComparisonSide({ label, side }: { label: string; side: StrategyComparisonRead["baseline"] }) {
  return (
    <section aria-label={`${label}回测`} className="flex min-w-0 flex-col gap-2">
      <h3 className="text-sm font-semibold">{label} · {side.strategy_name} {side.strategy_version}</h3>
      <dl className="flex min-w-0 flex-col gap-2">
        {Object.entries(side.parameters).map(([key, value]) => (
          <Fact key={key} label={key}>{value === null ? "空值" : String(value)}</Fact>
        ))}
        <Fact label="原始结果校验值">{side.artifact_hash}</Fact>
      </dl>
      <Link href={`/tasks/runs?operation=backtest.fixed&runId=${encodeURIComponent(side.run_id)}#run-detail`}
        className="w-fit text-sm text-primary underline underline-offset-4">查看{label}运行</Link>
    </section>
  );
}

function ConditionTable({ rows }: { rows: StrategyComparisonRead["conditions"] }) {
  return <Table aria-label="固定条件核对" className="table-fixed text-xs sm:text-sm [&_td]:px-1.5 [&_th]:px-1.5">
    <TableHeader><TableRow><TableHead>条件</TableHead><TableHead>基线</TableHead><TableHead>对照</TableHead></TableRow></TableHeader>
    <TableBody>{rows.map((row) => (
      <TableRow key={row.key}>
        <TableCell className="whitespace-normal">{row.label}</TableCell>
        <TableCell className="break-all whitespace-normal">{row.baseline}</TableCell>
        <TableCell className="break-all whitespace-normal">{row.variant}</TableCell>
      </TableRow>
    ))}</TableBody>
  </Table>;
}

type Metrics = NonNullable<StrategyComparisonRead["baseline_metrics"]>;
const metrics = [
  { key: "final_equity", title: "期末权益", format: money },
  { key: "total_return", title: "累计收益", format: percentage },
  { key: "maximum_drawdown", title: "最大回撤", format: percentage },
  { key: "total_direct_cost", title: "直接成本", format: money },
  { key: "fill_count", title: "成交笔数", format: money },
  { key: "blocked_count", title: "未成交笔数", format: money },
] as const;

function MetricTable({ baseline, variant }: { baseline: Metrics; variant: Metrics }) {
  return <Table aria-label="可比绩效" className="text-xs sm:text-sm [&_td]:px-2 [&_th]:px-2">
    <TableHeader><TableRow><TableHead>指标</TableHead><TableHead>基线</TableHead><TableHead>对照</TableHead></TableRow></TableHeader>
    <TableBody>{metrics.map(({ key, title, format }) => (
      <TableRow key={key}>
        <TableCell>{title}</TableCell>
        <TableCell className="tabular-nums">{format.format(Number(baseline[key]))}</TableCell>
        <TableCell className="tabular-nums">{format.format(Number(variant[key]))}</TableCell>
      </TableRow>
    ))}</TableBody>
  </Table>;
}

function ReviewForm({ result, token, onSaved, refresh, refreshing }: {
  result: StrategyComparisonRead;
  token: string;
  onSaved: (review: StrategyReviewRead) => void;
  refresh: () => void;
  refreshing: boolean;
}) {
  const id = useId();
  const [decision, setDecision] = useState<StrategyReviewSave["decision"] | "">(result.review?.decision ?? "");
  const [reason, setReason] = useState(result.review?.reason ?? "");
  const save = useMutation({
    mutationFn: (payload: StrategyReviewSave) => saveStrategyReview(
      token, result.baseline.run_id, result.variant.run_id, payload,
    ),
    onSuccess: onSaved,
  });
  const conflict = save.error instanceof ApiClientError && save.error.status === 409;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!decision || !reason.trim() || save.isPending || refreshing || conflict) return;
    save.mutate({
      expected_comparison_hash: result.comparison_hash,
      expected_revision: result.review_revision,
      decision,
      reason: reason.trim(),
    });
  }
  return (
    <form aria-label="人工复核" className="flex min-w-0 flex-col gap-3 border-t pt-4" onSubmit={submit}>
      <h3 className="text-sm font-semibold">对照策略的人工结论</h3>
      <FieldGroup>
        <Field>
          <FieldLabel htmlFor={`${id}-decision`}>复核结论</FieldLabel>
          <Select value={decision} onValueChange={(value) => setDecision(value as StrategyReviewSave["decision"])} disabled={save.isPending}>
            <SelectTrigger id={`${id}-decision`} className="w-full sm:w-48"><SelectValue placeholder="请选择人工结论" /></SelectTrigger>
            <SelectContent><SelectGroup>
              {Object.entries(dispositions).map(([key, label]) => <SelectItem key={key} value={key}>{label}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field>
          <FieldLabel htmlFor={`${id}-reason`}>复核理由</FieldLabel>
          <Textarea id={`${id}-reason`} value={reason} onChange={(event) => setReason(event.target.value)}
            maxLength={1000} required disabled={save.isPending} />
        </Field>
      </FieldGroup>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" disabled={!decision || !reason.trim() || save.isPending || refreshing || conflict}>保存人工结论</Button>
        {save.isPending ? <span role="status" className="text-sm text-muted-foreground">正在保存人工结论…</span> : null}
        {conflict ? <Button type="button" variant="outline" onClick={() => { save.reset(); refresh(); }}>重新读取比较</Button> : null}
      </div>
      {save.isError ? <ApiErrorAlert error={save.error} /> : null}
    </form>
  );
}
