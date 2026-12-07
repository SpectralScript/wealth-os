"use client";

import { useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { SelectField } from "@/components/ui/select-field";
import { formatChinaDateTime } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Publication = OpenApiSchemas["ModelPublicationRead"];
export type ModelPublicationState = { publication?: Publication | null; versions?: Publication[] };

export function useModelVersion(...scopeValues: string[]) {
  const scope = JSON.stringify(scopeValues);
  const [selection, setSelection] = useState({ scope, id: "" });
  return {
    version: selection.scope === scope ? selection.id : "",
    selectVersion: (id: string) => setSelection({ scope, id }),
  };
}

const short = (value: string) => value.replace(/^sha256:/, "").slice(0, 10);

export function ModelPublicationVersion({ data, version, selectVersion, latestLabel = "最新已发布" }: {
  data: ModelPublicationState | undefined;
  version: string;
  selectVersion: (id: string) => void;
  latestLabel?: string;
}) {
  const selected = data?.publication;
  const versions = data?.versions ?? [];
  const models = selected?.model_versions ?? [];
  const preview = models.slice(0, 2).map(short).join("、");
  if (!selected && !versions.length) return null;
  return <div className="grid min-w-0 gap-3 sm:grid-cols-[minmax(13rem,1fr)_2fr] sm:items-end">
    <SelectField label="报告版本" value={version || "latest"} options={[
      { value: "latest", label: latestLabel },
      ...versions.map((row) => ({ value: row.id, label: `${row.sample_date} · ${short(row.id)}` })),
    ]} onChange={(value) => selectVersion(value === "latest" ? "" : value)} />
    {selected ? <FactGrid facts={[
      { label: "报告发布", value: formatChinaDateTime(selected.published_at) },
      { label: "报告摘要", value: <span title={selected.id}>{short(selected.id)}</span> },
      ...(models.length ? [{
        label: "模型摘要",
        value: <span title={models.slice(0, 2).join("、")}>{preview}{models.length > 2 ? ` 等 ${models.length} 份` : ""}</span>,
      }] : []),
    ]} /> : null}
  </div>;
}
