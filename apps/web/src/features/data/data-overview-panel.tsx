import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { StatusPill } from "@/components/ui/status-pill";
import type { DataOverviewRead } from "@/types/datahub";

import { formatDateTime, jobStatusText, toneForDatasetStatus } from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataOverviewPanelProps = {
  overview: DataOverviewRead | null;
};

export function DataOverviewPanel({ overview }: DataOverviewPanelProps) {
  if (!overview) {
    return null;
  }

  return (
    <>
      <DataSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
          <Metric label="数据集" value={overview.summary.dataset_count} />
          <Metric label="可用" value={overview.summary.ready_dataset_count} />
          <Metric label="降级" value={overview.summary.degraded_dataset_count} />
          <Metric label="失败" value={overview.summary.failed_dataset_count} />
          <Metric label="质量问题" value={overview.summary.open_quality_issue_count} />
          <Metric label="运行中任务" value={overview.summary.running_job_count} />
        </div>
      </DataSection>

      <DataSection title="数据集状态矩阵">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>数据集</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>来源策略</TableHead>
              <TableHead>最新数据</TableHead>
              <TableHead>质量问题</TableHead>
              <TableHead>最近同步</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {overview.datasets.map((dataset) => (
              <TableRow key={dataset.code}>
                <TableCell>
                  <div className="font-medium text-foreground">{dataset.name}</div>
                  <div className="mt-1 text-xs text-muted-foreground">
                    {dataset.market ?? "跨市场"} · {dataset.category}
                  </div>
                </TableCell>
                <TableCell>
                  <div className="flex flex-col gap-2">
                    <StatusPill tone={toneForDatasetStatus(dataset.status)}>
                      {jobStatusText(dataset.status)}
                    </StatusPill>
                    <span className="text-xs text-muted-foreground">{dataset.status_reason}</span>
                  </div>
                </TableCell>
                <TableCell>
                  <div className="flex flex-col gap-1 text-sm">
                    <span>主数据源 {dataset.primary_provider_name ?? "未配置"}</span>
                    <span className="text-muted-foreground">
                      备用数据源 {dataset.fallback_provider_names.join("、") || "未配置"}
                    </span>
                  </div>
                </TableCell>
                <TableCell>{dataset.latest_data_at ?? "尚无记录"}</TableCell>
                <TableCell>
                  {dataset.open_quality_issue_count > 0
                    ? `${dataset.open_quality_issue_count} 个`
                    : "无"}
                </TableCell>
                <TableCell>
                  {dataset.latest_job ? (
                    <div className="flex flex-col gap-1 text-sm">
                      <span>{jobStatusText(dataset.latest_job.status)}</span>
                      <span className="text-muted-foreground">
                        {formatDateTime(dataset.latest_success_at)}
                      </span>
                    </div>
                  ) : (
                    "暂无任务"
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </DataSection>
    </>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-md border border-border bg-muted/20 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
    </div>
  );
}
