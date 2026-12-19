import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import type {
  ResearchDataContextRead,
  ResearchEvidenceRecordRead,
} from "@/types/research";

import { formatDateTime } from "./research-format";
import { ResearchMetric, ResearchSection } from "./research-workspace-frame";

type ResearchDataContextPanelProps = {
  context: ResearchDataContextRead | null;
};

function scalarValueText(value: unknown) {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (typeof value === "string") {
    return value.length > 120 ? `${value.slice(0, 120)}…` : value;
  }
  return null;
}

function evidenceValues(record: ResearchEvidenceRecordRead) {
  const entries: string[] = [];
  for (const [key, value] of Object.entries(record.values)) {
    const text = scalarValueText(value);
    if (text !== null) {
      entries.push(`${key}: ${text}`);
    }
    if (entries.length === 4) {
      break;
    }
  }
  return entries.length > 0 ? entries.join("；") : "无可展示的标量字段";
}

function EvidenceTable({
  emptyDescription,
  emptyTitle,
  records,
  recoveryHref,
  recoveryLabel,
}: {
  emptyDescription: string;
  emptyTitle: string;
  records: ResearchEvidenceRecordRead[];
  recoveryHref: string;
  recoveryLabel: string;
}) {
  return (
    <Table>
      <TableColumns columns={["序列 / 标的", "期间", "原始值", "来源证据", "可知时间"]} />
      <TableBody>
        {records.map((record) => (
          <TableRow key={record.record_id}>
            <TableCell>
              <div className="font-medium text-foreground">{record.subject}</div>
              <div className="mt-1 text-xs text-muted-foreground">
                {record.data_item_code}
              </div>
            </TableCell>
            <TableCell>{record.period}</TableCell>
            <TableCell className="max-w-xl break-words text-sm leading-6">
              {evidenceValues(record)}
            </TableCell>
            <TableCell>
              <InlineGroup>
                <Badge variant="secondary">{record.provider_code}</Badge>
                {record.revision_count > 1 ? (
                  <Badge variant="outline">{record.revision_count} 个版本</Badge>
                ) : null}
                {record.values_truncated ? (
                  <Badge variant="outline">字段已截断</Badge>
                ) : null}
              </InlineGroup>
              <div className="mt-2 font-mono text-xs text-muted-foreground">
                {record.source_hash.slice(0, 20)}…
              </div>
            </TableCell>
            <TableCell>{formatDateTime(record.known_at)}</TableCell>
          </TableRow>
        ))}
        {records.length === 0 ? (
          <TableRow>
            <TableCell colSpan={5}>
              <EmptyState
                action={
                  <EmptyActionGroup label={`${emptyTitle}恢复路径`}>
                    <Button asChild size="sm">
                      <Link href={recoveryHref}>{recoveryLabel}</Link>
                    </Button>
                    <Button asChild size="sm" variant="outline">
                      <Link href="/data/sources">查看同步任务</Link>
                    </Button>
                  </EmptyActionGroup>
                }
                title={emptyTitle}
              >
                {emptyDescription}
              </EmptyState>
            </TableCell>
          </TableRow>
        ) : null}
      </TableBody>
    </Table>
  );
}

export function ResearchDataContextPanel({ context }: ResearchDataContextPanelProps) {
  const stockLabel = useStockLabel();
  const macroRecords = context?.macro_records ?? [];
  const moneyFlowRecords = context?.money_flow_records ?? [];
  const providerCount = new Set(
    [...macroRecords, ...moneyFlowRecords].map((record) => record.provider_code),
  ).size;

  return (
    <>
      <ResearchSection
        description="仅呈现查询时点前已经可知的最新来源版本；不同 provider 的字段口径未经统一时不自动合并或排名。"
        title="证据摘要"
      >
        <ContentLayout layout="summary" spacing="compact">
          <ResearchMetric label="宏观序列" value={macroRecords.length} />
          <ResearchMetric label="资金流序列" value={moneyFlowRecords.length} />
          <ResearchMetric label="数据源" value={providerCount} />
          <ResearchMetric
            label="开放质量问题"
            value={context?.open_quality_issue_count ?? 0}
          />
        </ContentLayout>
      </ResearchSection>

      {context?.findings.map((finding) => (
        <Alert key={finding}>
          <AlertDescription>{finding}</AlertDescription>
        </Alert>
      ))}

      <ResearchSection
        description="每个 provider 和指标只展示查询时点前最新期间，保留版本数、来源哈希和可知时间。"
        title="宏观指标证据"
      >
        <EvidenceTable
          emptyDescription="暂无宏观指标证据。先同步 CPI、PMI、GDP、货币供应或社会融资等数据，再回到研究页核对来源版本。"
          emptyTitle="暂无宏观指标证据"
          records={macroRecords}
          recoveryHref="/data/assets/market_documents"
          recoveryLabel="检查宏观数据项"
        />
      </ResearchSection>

      <ResearchSection
        description={
          context?.symbol
            ? `仅展示 ${stockLabel(context.symbol)} 的最新资金流来源证据，不把不同口径自动汇总为交易信号。`
            : "当前未选择标的，仅展示市场级资金流来源证据。"
        }
        title="资金流证据"
      >
        <EvidenceTable
          emptyDescription={
            context?.symbol
              ? `暂无 ${stockLabel(context.symbol)} 的资金流证据。先同步对应标的，再检查 provider 字段口径和质量问题。`
              : "暂无市场级资金流证据。可先在研究上下文选择标的，或同步沪深港通等市场资金流数据。"
          }
          emptyTitle="暂无资金流证据"
          records={moneyFlowRecords}
          recoveryHref="/data/assets/market_documents"
          recoveryLabel="检查资金流数据项"
        />
      </ResearchSection>
    </>
  );
}
