"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useId, useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { factorComparisonHref, fetchComparison, fetchComparisonViews } from "@/lib/api/factor-comparisons";
import { fetchRuns } from "@/lib/api/program-runs";
import { formatChinaDateTime } from "@/lib/time";
import type { RunSummary } from "@/types/program-run";

import { comparisonJudgments, FactorComparisonResult } from "./factor-comparison-result";

const uuid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/;

export function FactorComparisonWorkspace() {
  const { accessToken, user } = useSession();
  const params = useSearchParams();
  const left = params.get("left") ?? "";
  const right = params.get("right") ?? "";
  return (
    <PageStack>
      <PageIntroCard
        title="因子比较与筛选"
        description="选择两条已保存的固定评估，先核对样本与收益口径，再保存筛选条件和研究判断。"
        actions={<Button asChild variant="outline"><Link href="/tasks/runs?operation=factor.evaluate&status=SUCCEEDED">查看评估运行</Link></Button>}
      />
      {user && accessToken ? (
        <>
          <ComparisonPicker key={`${user.id}:${left}:${right}`} token={accessToken} owner={user.id} left={left} right={right} />
          <RecentViews key={user.id} token={accessToken} owner={user.id} />
        </>
      ) : <LoginRequiredState>登录后比较本人固定评估。</LoginRequiredState>}
    </PageStack>
  );
}

function ComparisonPicker({ token, owner, left, right }: { token: string; owner: string; left: string; right: string }) {
  const router = useRouter();
  const [selectedLeft, setLeft] = useState(left);
  const [selectedRight, setRight] = useState(right);
  const samePair = left === selectedLeft && right === selectedRight;
  const ready = uuid.test(selectedLeft) && uuid.test(selectedRight) && selectedLeft !== selectedRight;
  const runs = useInfiniteQuery({
    queryKey: ["factor-comparison-runs", owner],
    queryFn: ({ pageParam, signal }) => fetchRuns(token, "SUCCEEDED", pageParam ?? undefined, signal, "factor.evaluate"),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    retry: false,
    gcTime: 0,
  });
  const comparison = useQuery({
    queryKey: ["factor-comparison", owner, left, right],
    queryFn: ({ signal }) => fetchComparison(token, left, right, signal),
    enabled: ready && samePair,
    retry: false,
    gcTime: 0,
  });
  const options = [...new Map(runs.data?.pages.flatMap((page) => page.items)
    .filter((run) => run.factor_evaluation && run.has_result)
    .map((run) => [run.run_id, run])).values()];

  return (
    <>
      <Card>
        <CardHeader><CardTitle>选择固定评估</CardTitle></CardHeader>
        <CardContent className="flex min-w-0 flex-col gap-4">
          {runs.isPending ? <LoadingState>正在读取本人已保存的评估</LoadingState> : null}
          {runs.isError ? <ApiErrorAlert error={runs.error} onRetry={() => void runs.refetch()} /> : null}
          {runs.isSuccess && !options.length && !runs.hasNextPage ? (
            <EmptyState title="还没有可选的固定评估" action={<Button asChild variant="outline"><Link href="/quant/factors">前往因子目录</Link></Button>}>
              完成固定评估并保存结果后，可在此选择运行。
            </EmptyState>
          ) : null}
          <form className="flex min-w-0 flex-col gap-4" onSubmit={(event) => {
            event.preventDefault();
            if (!ready || comparison.isFetching) return;
            if (samePair) void comparison.refetch();
            else router.push(factorComparisonHref(selectedLeft, selectedRight));
          }}>
            <FieldGroup className="grid gap-4 sm:grid-cols-2">
              <RunPicker label="左侧评估" value={selectedLeft} other={selectedRight} onChange={setLeft} options={options} />
              <RunPicker label="右侧评估" value={selectedRight} other={selectedLeft} onChange={setRight} options={options} />
            </FieldGroup>
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={!ready || (samePair && comparison.isFetching)}>比较固定评估</Button>
              {runs.hasNextPage ? <Button type="button" variant="outline" disabled={runs.isFetching} onClick={() => void runs.fetchNextPage()}>载入更早评估</Button> : null}
            </div>
          </form>
        </CardContent>
      </Card>
      {samePair && ready ? (
        comparison.isError ? <ApiErrorAlert error={comparison.error} onRetry={() => void comparison.refetch()} /> :
        comparison.isPending ? <LoadingState>正在验真两个固定制品</LoadingState> :
        <FactorComparisonResult token={token} owner={owner} result={comparison.data} refreshing={comparison.isFetching} />
      ) : null}
    </>
  );
}

function RunPicker({ label, value, other, onChange, options }: {
  label: string; value: string; other: string; onChange: (value: string) => void; options: RunSummary[];
}) {
  const id = useId();
  const fromLink = value && !options.some((run) => run.run_id === value);
  return (
    <Field className="min-w-0">
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Select value={value} onValueChange={onChange} disabled={!options.length && !value}>
        <SelectTrigger id={id} className="w-full min-w-0"><SelectValue placeholder="选择已保存评估" /></SelectTrigger>
        <SelectContent><SelectGroup>
          {fromLink ? <SelectItem value={value}>已选择 · {value.slice(0, 8)}</SelectItem> : null}
          {options.map((run) => (
            <SelectItem key={run.run_id} value={run.run_id} disabled={other === run.run_id}>
              {run.factor_evaluation?.factor} · {run.factor_evaluation?.horizon} 日 · {run.factor_evaluation?.direction === 1 ? "正向" : "反向"} · {run.run_id.slice(0, 8)}
            </SelectItem>
          ))}
        </SelectGroup></SelectContent>
      </Select>
    </Field>
  );
}

function RecentViews({ token, owner }: { token: string; owner: string }) {
  const views = useQuery({
    queryKey: ["factor-comparison-views", owner],
    queryFn: ({ signal }) => fetchComparisonViews(token, signal),
    retry: false,
    gcTime: 0,
  });
  return (
    <Card>
      <CardHeader><CardTitle>最近保存的筛选视图</CardTitle></CardHeader>
      <CardContent>
        {views.isPending ? <LoadingState>正在读取本人筛选视图</LoadingState> :
          views.isError ? <ApiErrorAlert error={views.error} onRetry={() => void views.refetch()} /> :
          views.data.length ? (
            <ul className="flex flex-col gap-2">
              {views.data.map((view) => (
                <li key={`${view.left_run_id}:${view.right_run_id}`}>
                  <Link className="break-words text-sm text-primary underline underline-offset-4" href={factorComparisonHref(view.left_run_id, view.right_run_id)}>
                    {view.left_run_id.slice(0, 8)} / {view.right_run_id.slice(0, 8)} · {comparisonJudgments[view.judgment]} · {formatChinaDateTime(view.updated_at)}
                  </Link>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted-foreground">还没有保存的筛选视图。</p>}
      </CardContent>
    </Card>
  );
}
