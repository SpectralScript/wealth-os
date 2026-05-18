import { EmptyState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { StatusPill } from "@/components/ui/status-pill";
import type { DataJobRead } from "@/types/datahub";

import { datasetLabel, jobStatusText, jobTypeText } from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataJobPanelProps = {
  jobs: DataJobRead[];
  isReady: boolean;
};

export function DataJobPanel({ jobs, isReady }: DataJobPanelProps) {
  return (
    <DataSection
      description="查看 DataHub 同步任务的执行状态、来源和写入统计。"
      title="同步任务记录"
    >
      {jobs.length > 0 ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>同步数据</TableHead>
              <TableHead>数据源</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>任务类型</TableHead>
              <TableHead>抓取</TableHead>
              <TableHead>写入/更新/失败</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {jobs.map((job) => (
              <TableRow key={job.id}>
                <TableCell>{datasetLabel(job.dataset)}</TableCell>
                <TableCell>{job.provider_code} · {job.market ?? "默认市场"}</TableCell>
                <TableCell>
                  <StatusPill tone={job.status === "completed" ? "ok" : "neutral"}>
                    {jobStatusText(job.status)}
                  </StatusPill>
                </TableCell>
                <TableCell>{jobTypeText(job.job_type)}</TableCell>
                <TableCell>{job.records_fetched}</TableCell>
                <TableCell>
                  {job.records_inserted} / {job.records_updated} / {job.records_failed}
                  {job.error_message ? (
                    <p className="mt-1 text-xs text-danger">{job.error_message}</p>
                  ) : null}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : null}
      {isReady && jobs.length === 0 ? (
        <EmptyState>暂无同步记录。</EmptyState>
      ) : null}
    </DataSection>
  );
}
