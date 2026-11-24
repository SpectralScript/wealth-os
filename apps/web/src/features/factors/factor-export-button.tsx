"use client";

import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import type { SavedResult } from "@/types/program-run";

import { loadEvaluationExport } from "./factor-export";

export function FactorEvaluationExport({ token, runId, saved }: { token: string; runId: string; saved: SavedResult }) {
  return <FactorExportButton label="下载完整评估 JSON" load={() => loadEvaluationExport(token, runId, saved)} />;
}

export function FactorExportButton({ label, load, disabled }: {
  label: string;
  load: () => Promise<{ filename: string; payload: object }>;
  disabled?: boolean;
}) {
  const download = useMutation({ mutationFn: load });
  function start() {
    download.mutate(undefined, {
      onSuccess: ({ filename, payload }) => {
        const content = new Blob([JSON.stringify(payload, null, 2) + "\n"], { type: "application/json;charset=utf-8" });
        const url = URL.createObjectURL(content);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = filename;
        anchor.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 0);
      },
    });
  }
  return (
    <div className="flex min-w-0 flex-col items-start gap-2">
      <Button type="button" variant="outline" size="sm" onClick={start} disabled={disabled || download.isPending}>
        <Download data-icon="inline-start" />
        {download.isPending ? "正在验真准备下载…" : label}
      </Button>
      {download.isError ? <ApiErrorAlert error={download.error} onRetry={disabled ? undefined : start} /> : null}
    </div>
  );
}
