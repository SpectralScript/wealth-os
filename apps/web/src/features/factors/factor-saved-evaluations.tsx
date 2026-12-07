"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { SelectField } from "@/components/ui/select-field";
import { JsonDownloadButton } from "@/features/program-runs/json-download-button";
import { validateReportResult } from "@/features/program-runs/run-report-export";
import { fetchRunDetail, fetchRuns, readRunResult } from "@/lib/api/program-runs";
import type { FactorDiagnosticResult } from "@/types/program-run";

import { FactorReadError } from "./factor-read-error";
import { FactorResearchEvaluation } from "./factor-research-evaluation";

const dateLabel = new Intl.DateTimeFormat("zh-CN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Shanghai" });

export function FactorSavedEvaluations({ token, owner, factor, candidateHorizons }: {
  token: string; owner: string; factor: string; candidateHorizons: number[];
}) {
  const [selection, setSelection] = useState<string>();
  const runs = useInfiniteQuery({
    queryKey: ["factor-detail-saved-evaluations", owner],
    queryFn: ({ pageParam, signal }) => fetchRuns(token, "SUCCEEDED", pageParam ?? undefined, signal, "factor.evaluate"),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    retry: false,
  });
  const matches = (runs.data?.pages.flatMap((page) => page.items) ?? []).filter((run) =>
    run.has_result && run.factor_evaluation?.factor === factor);
  const runId = selection ?? matches[0]?.run_id;
  const saved = useQuery({
    queryKey: ["factor-detail-saved-result", owner, factor, runId],
    enabled: Boolean(runId),
    retry: false,
    queryFn: async ({ signal }) => {
      const [run, result] = await Promise.all([fetchRunDetail(token, runId!, signal), readRunResult(token, runId!, signal)]);
      const checked = validateReportResult("factor.evaluate", run.result_reference, result);
      const data = checked.result as FactorDiagnosticResult;
      if (data.input.factor !== factor) throw new Error("已保存的评估与当前因子不符。");
      return data;
    },
  });
  const report = saved.data;
  return <div className="grid gap-3">
    {runs.isPending || (runId && saved.isPending) ? <LoadingState>正在读取已保存评估</LoadingState> : null}
    {runs.isError ? <FactorReadError error={runs.error} retry={() => void runs.refetch()} /> : null}
    {matches.length ? <SelectField className="max-w-sm" label="已保存评估" value={runId ?? ""} onChange={setSelection}
      options={matches.map((run) => ({ value: run.run_id, label: `${dateLabel.format(new Date(run.created_at))} · ${run.factor_evaluation?.horizon} 个交易日` }))} /> : null}
    {!matches.length && runs.isSuccess ? <EmptyState title={runs.hasNextPage ? "本页暂无该因子的评估" : "暂无因子研究报告"}>
      {candidateHorizons.length ? `候选预测周期为 ${candidateHorizons.join("、")} 个交易日。` : null}
    </EmptyState> : null}
    {runs.hasNextPage ? <Button className="w-fit" size="sm" variant="outline"
      disabled={runs.isFetchingNextPage} onClick={() => void runs.fetchNextPage()}>{runs.isFetchingNextPage ? "正在读取…" : "查找更早的评估"}</Button> : null}
    {saved.isError ? <FactorReadError error={saved.error} retry={() => void saved.refetch()} /> : null}
    {report ? <FactorResearchEvaluation key={runId} analysisKind="固定评估" excludedSections={report.excluded_sections}
      actions={<JsonDownloadButton label="下载已保存评估" load={async () => ({
        filename: `${factor}-${runId}.json`, payload: report,
      })} />}
      result={{
      ...report.summary, mode: "cross_section", horizon: report.input.parameters.horizon,
      pearson_icir: report.summary.icir, ic_series: report.ic_series,
      group_returns: report.group_series.map((row) => ({
        sample_date: row.cross_section, returns: row.returns_by_group, long_short_return: row.long_short_return,
      })),
    }} candidateHorizons={candidateHorizons} scope={report.input.parameters.direction === 1 ? "正向" : "反向"} /> : null}
  </div>;
}
