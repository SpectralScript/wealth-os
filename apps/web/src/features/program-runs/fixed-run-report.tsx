"use client";

import { InlineGroup } from "@/components/layout/inline-group";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { FactorDiagnostics } from "@/features/factors/factor-diagnostics";
import { FactorEvaluationFacts } from "@/features/factors/factor-evaluation-facts";
import { AttachFactorReport } from "@/features/research/attach-factor-report";
import { type FactorDiagnosticResult, type SavedResult } from "@/types/program-run";

import { JsonDownloadButton } from "./json-download-button";

import { loadRunReportExport, runReportDefinitions, type ReportOperation } from "./run-report-export";
import { StrategyResultFacts } from "./strategy-result-facts";

export function FixedRunReport({ operation, token, runId, saved }: {
  operation: ReportOperation;
  token: string;
  runId: string;
  saved: SavedResult;
}) {
  const definition = runReportDefinitions[operation];
  const factorInput = operation === "factor.evaluate" ? (saved.result as FactorDiagnosticResult).input : null;
  const factor = factorInput ? `因子评估 · ${factorInput.factor} · ${factorInput.parameters.horizon} 日` : null;
  return (
    <section aria-label={definition.title} className="flex min-w-0 flex-col gap-4">
      <InlineGroup align="start" justify="between" spacing="default">
        <div className="flex flex-col gap-1">
          <h3 className="font-semibold">{definition.title}</h3>
          <p className="text-sm text-muted-foreground">下载包含本报告的数据，保留原始单位及精度。</p>
        </div>
        <InlineGroup align="stretch">
          {factor ? <AttachFactorReport key={runId} runId={runId} token={token} title={factor.slice(0, 160)} /> : null}
          <JsonDownloadButton
            key={`${runId}:${String(saved.reference.manifest_hash)}`}
            label={definition.downloadLabel}
            load={() => loadRunReportExport(token, runId, operation, saved)}
          />
        </InlineGroup>
      </InlineGroup>
      <FactGrid columns={2} className="gap-3 text-sm">
        <Fact label="内容摘要">{String(saved.reference.artifact_hash)}</Fact>
        <Fact label="清单摘要">{String(saved.reference.manifest_hash)}</Fact>
      </FactGrid>
      {operation === "factor.evaluate" ? (
        <>
          <FactorEvaluationFacts result={saved.result} />
          <FactorDiagnostics saved={saved} />
        </>
      ) : <StrategyResultFacts value={saved.result} />}
    </section>
  );
}
