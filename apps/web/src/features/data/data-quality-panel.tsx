import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import type { DataQualityIssueRead } from "@/types/datahub";

import {
  datasetLabel,
  formatDateTime,
  issueStatusText,
  issueTypeText,
  toneForSeverity,
} from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataQualityPanelProps = {
  qualityIssues: DataQualityIssueRead[];
  isReady: boolean;
};

export function DataQualityPanel({
  qualityIssues,
  isReady,
}: DataQualityPanelProps) {
  return (
    <DataSection
      description="集中跟踪待处理的数据完整性、时效性和一致性问题。"
      title="数据质量问题"
    >
      <div className="flex flex-col gap-3">
        {qualityIssues.map((issue) => (
          <Card className="border-warning/30 bg-warning/5 shadow-none" key={issue.id}>
            <CardContent className="p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-foreground">{issueTypeText(issue.issue_type)}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {datasetLabel(issue.dataset)} / {issue.symbol ?? issue.market ?? "-"}
                  </p>
                </div>
                <StatusPill tone={toneForSeverity(issue.severity)}>{issue.severity}</StatusPill>
              </div>
              <p className="mt-4 text-sm leading-6 text-foreground">{issue.description}</p>
              <p className="mt-2 text-xs text-muted-foreground">
                {issueStatusText(issue.status)} · 发现时间 {formatDateTime(issue.created_at)}
              </p>
            </CardContent>
          </Card>
        ))}
        {isReady && qualityIssues.length === 0 ? (
          <EmptyState>暂无待处理的数据质量问题。</EmptyState>
        ) : null}
      </div>
    </DataSection>
  );
}
