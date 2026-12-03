import { Badge } from "@/components/ui/badge";
import { StatusPill } from "@/components/ui/status-pill";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorStatuses } from "./factor-catalog-query";

export const factorUsageLabels = { predictor: "预测研究", risk: "风险暴露", control: "样本分层" } as const;
type FactorUsage = keyof typeof factorUsageLabels;

export function factorPresentationStatus(
  coverage: OpenApiSchemas["FactorCoverageRead"],
  definition: OpenApiSchemas["FactorSummaryRead"] | null,
): keyof typeof factorStatuses {
  if (!definition) return "missing";
  if (coverage.status === "fixed_cross_section") return "fixed";
  return definition.availability_reason === null ? "supported" : "limited";
}

export function factorCoverageLabel({ code, name }: OpenApiSchemas["FactorCoverageRead"]) {
  return `${code} · ${name}`;
}

export function factorCategoryLabel({ code, name }: OpenApiSchemas["FactorCategoryRead"]) {
  return `${code} · ${name}`;
}

export function FactorUsageTags({ tags }: { tags?: readonly FactorUsage[] }) {
  if (!tags?.length) return null;
  return (
    <div className="flex flex-wrap gap-1" role="group" aria-label="研究用途">
      {tags.map((tag) => <Badge key={tag} variant="secondary">{factorUsageLabels[tag]}</Badge>)}
    </div>
  );
}

const statusTones = { supported: "ok", fixed: "neutral", limited: "degraded", missing: "degraded" } as const;

export function FactorStatus({ status }: { status: keyof typeof factorStatuses }) {
  return <StatusPill tone={statusTones[status]}>{factorStatuses[status]}</StatusPill>;
}
