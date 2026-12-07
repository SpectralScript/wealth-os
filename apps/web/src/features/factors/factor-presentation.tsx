import { Badge } from "@/components/ui/badge";
import { StatusPill } from "@/components/ui/status-pill";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { type FactorObject, factorObjectLabels, factorStatuses } from "./factor-catalog-query";

export const factorUsageLabels = { predictor: "预测研究", risk: "风险暴露", control: "样本分层" } as const;
type FactorUsage = keyof typeof factorUsageLabels;

export function factorPresentationStatus(
  definition: OpenApiSchemas["FactorSummaryRead"] | null,
  missingInputs?: readonly string[],
): keyof typeof factorStatuses {
  if (!definition || definition.availability_reason) return "unsupported";
  return missingInputs?.length ? "waiting" : "supported";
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

export function FactorObjectTags({ objects }: { objects: readonly FactorObject[] }) {
  return <div className="flex flex-wrap gap-1" role="group" aria-label="适用对象">
    {objects.map((object) => <Badge key={object} variant="outline" className="whitespace-nowrap px-2">{factorObjectLabels[object]}</Badge>)}
  </div>;
}

const statusTones = { supported: "ok", waiting: "degraded", unsupported: "neutral" } as const;

export function FactorStatus({ status }: { status: keyof typeof factorStatuses }) {
  return <StatusPill tone={statusTones[status]}>{factorStatuses[status]}</StatusPill>;
}

export function factorHeatColor(value?: number | null, extent = 1) {
  if (value == null || value === 0) return undefined;
  const color = value < 0 ? "--chart-4" : "--primary";
  const intensity = Math.min(1, Math.abs(value) / extent);
  return `hsl(var(${color}) / ${0.07 + 0.28 * intensity})`;
}

export function factorCorrelationExtent(magnitude: number) {
  return [0.1, 0.2, 0.3, 0.5, 0.75].find((edge) => edge >= magnitude) ?? 1;
}
