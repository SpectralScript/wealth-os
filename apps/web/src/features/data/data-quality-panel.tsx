import { useMemo, useState } from "react";
import { Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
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

const allQualityDatasetsValue = "__all_quality_datasets";
const allQualitySeveritiesValue = "__all_quality_severities";

export function DataQualityPanel({
  qualityIssues,
  isReady,
}: DataQualityPanelProps) {
  const [query, setQuery] = useState("");
  const [datasetFilter, setDatasetFilter] = useState(allQualityDatasetsValue);
  const [severityFilter, setSeverityFilter] = useState(allQualitySeveritiesValue);

  const datasets = useMemo(
    () => Array.from(new Set(qualityIssues.map((issue) => issue.dataset))).filter(Boolean),
    [qualityIssues],
  );
  const severities = useMemo(
    () => Array.from(new Set(qualityIssues.map((issue) => issue.severity))).filter(Boolean),
    [qualityIssues],
  );
  const filteredIssues = useMemo(
    () =>
      qualityIssues.filter((issue) => {
        if (datasetFilter !== allQualityDatasetsValue && issue.dataset !== datasetFilter) {
          return false;
        }
        if (severityFilter !== allQualitySeveritiesValue && issue.severity !== severityFilter) {
          return false;
        }
        const normalizedQuery = query.trim().toLowerCase();
        if (!normalizedQuery) {
          return true;
        }
        return buildQualityIssueSearchText(issue).includes(normalizedQuery);
      }),
    [datasetFilter, query, qualityIssues, severityFilter],
  );

  function clearFilters() {
    setQuery("");
    setDatasetFilter(allQualityDatasetsValue);
    setSeverityFilter(allQualitySeveritiesValue);
  }

  return (
    <DataSection
      description="集中跟踪待处理的数据完整性、时效性和一致性问题。"
      title="数据质量问题"
    >
      <div className="flex flex-col gap-3">
        {qualityIssues.length > 0 ? (
          <div className="flex flex-col gap-3">
            <Field>
              <FieldLabel htmlFor="quality-issue-search">搜索质量问题</FieldLabel>
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  aria-label="搜索质量问题"
                  className="pl-9"
                  id="quality-issue-search"
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="输入数据集、标的、类型或描述"
                  value={query}
                />
              </div>
            </Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="quality-dataset-filter">问题数据集</FieldLabel>
                <Select onValueChange={setDatasetFilter} value={datasetFilter}>
                  <SelectTrigger aria-label="问题数据集" id="quality-dataset-filter">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value={allQualityDatasetsValue}>全部数据集</SelectItem>
                      {datasets.map((dataset) => (
                        <SelectItem key={dataset} value={dataset}>
                          {datasetLabel(dataset)}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              <Field>
                <FieldLabel htmlFor="quality-severity-filter">严重级别</FieldLabel>
                <Select onValueChange={setSeverityFilter} value={severityFilter}>
                  <SelectTrigger aria-label="严重级别" id="quality-severity-filter">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value={allQualitySeveritiesValue}>全部级别</SelectItem>
                      {severities.map((severity) => (
                        <SelectItem key={severity} value={severity}>
                          {severity}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
            </div>
            <p className="text-xs text-muted-foreground">
              当前显示 {filteredIssues.length} / {qualityIssues.length} 个问题
            </p>
          </div>
        ) : null}

        {filteredIssues.map((issue) => (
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
        {isReady && qualityIssues.length > 0 && filteredIssues.length === 0 ? (
          <EmptyState title="没有匹配的质量问题">
            <div className="flex flex-col items-start gap-3">
              <span>请调整搜索关键词、问题数据集或严重级别。</span>
              <Button onClick={clearFilters} type="button" variant="outline">
                清空筛选
              </Button>
            </div>
          </EmptyState>
        ) : null}
      </div>
    </DataSection>
  );
}

function buildQualityIssueSearchText(issue: DataQualityIssueRead) {
  return [
    issueTypeText(issue.issue_type),
    issue.issue_type,
    datasetLabel(issue.dataset),
    issue.dataset,
    issue.provider_code,
    issue.market,
    issue.symbol,
    issue.severity,
    issue.status,
    issue.description,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}
