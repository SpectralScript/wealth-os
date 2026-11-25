"use client";

import { FactorDiagnostics } from "@/features/factors/factor-diagnostics";
import { FactorEvaluationFacts } from "@/features/factors/factor-evaluation-facts";
import type { SavedResult } from "@/types/program-run";

import { JsonDownloadButton } from "./json-download-button";
import { Fact } from "./run-presenters";
import { loadRunReportExport, runReportDefinitions, type ReportOperation } from "./run-report-export";
import { StrategyResultFacts } from "./strategy-result-facts";

export function FixedRunReport({ operation, token, runId, saved }: {
  operation: ReportOperation;
  token: string;
  runId: string;
  saved: SavedResult;
}) {
  const definition = runReportDefinitions[operation];
  return (
    <section aria-label={definition.title} className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <h3 className="font-semibold">{definition.title}</h3>
          <p className="text-sm text-muted-foreground">下载包含本报告的数据，保留原始单位及精度。</p>
        </div>
        <JsonDownloadButton
          key={`${runId}:${String(saved.reference.manifest_hash)}`}
          label={definition.downloadLabel}
          load={() => loadRunReportExport(token, runId, operation, saved)}
        />
      </div>
      <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
        <Fact label="内容摘要">{String(saved.reference.artifact_hash)}</Fact>
        <Fact label="清单摘要">{String(saved.reference.manifest_hash)}</Fact>
      </dl>
      {operation === "factor.evaluate" ? (
        <>
          <FactorEvaluationFacts result={saved.result} />
          <FactorDiagnostics saved={saved} />
        </>
      ) : <StrategyResultFacts value={saved.result} />}
    </section>
  );
}
