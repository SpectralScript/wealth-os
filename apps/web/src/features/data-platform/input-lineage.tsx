import { ContentLayout } from "@/components/ui/content-layout";
import type { InputInspectionRead } from "@/types/data-platform";

type Lineage = Pick<InputInspectionRead["source"], "versions" | "sources">;

export function InputLineage({ versions, sources }: Lineage) {
  return <ContentLayout spacing="compact">
    {versions.map((version) => <details key={version.version_id} className="min-w-0 text-sm">
      <summary className="cursor-pointer break-words">{version.data_name} · {version.kind}</summary>
      <dl className="mt-3 flex min-w-0 flex-col gap-2 break-all text-xs">
        <dt className="text-muted-foreground">版本身份</dt><dd className="font-mono">{version.version_id}</dd>
        <dt className="text-muted-foreground">规格历史声明</dt><dd>{version.declared_history_mode}</dd>
        <dt className="text-muted-foreground">配方身份</dt><dd className="font-mono">{version.recipe_hash}</dd>
        <dt className="text-muted-foreground">直接上游版本</dt><dd className="font-mono">{version.upstream_versions.join("、") || "无版本边"}</dd>
        <dt className="text-muted-foreground">直接采集记录</dt><dd className="font-mono">{version.source_snapshot_ids.join("、") || "无采集边"}</dd>
      </dl>
    </details>)}
    {sources.map((source) => <details key={source.snapshot_id} className="min-w-0 text-sm">
      <summary className="cursor-pointer">{source.source_name} · 来源采集记录</summary>
      <dl className="mt-3 flex flex-col gap-2 break-all text-xs">
        <dt className="text-muted-foreground">采集身份与原始版本</dt><dd className="font-mono">{source.snapshot_id}<br />{source.raw_version_id}</dd>
        <dt className="text-muted-foreground">采集时刻与原始物理行</dt><dd>{source.retrieved_at} · {source.row_count} 行</dd>
      </dl>
    </details>)}
  </ContentLayout>;
}
