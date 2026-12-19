import { PagedItems } from "@/components/ui/paged-items";
import Link from "next/link";
import { useId, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import type { ComparisonPreview } from "@/lib/api/model-comparisons";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Side = OpenApiSchemas["ModelComparisonSide"];
type Metric = OpenApiSchemas["ValidationSessionMetric"];
type Partition = OpenApiSchemas["ExperimentPartition"];

const differenceLabels = {
  dataset: "锁定的数据集、时点或历史口径不同",
  label_features: "标签定义或特征不同",
  source: "源码、实现、随机种子或统计契约不同",
  split: "开发窗口、交易日历或切分规则不同",
  holdout: "锁定测试范围或成员摘要不同",
  validation_members: "验证使用的特征或标签数据集不同",
  paired_coverage: "开发验证会话或配对覆盖不同",
  same_model_spec: "两条验证来自同一模型规格",
} satisfies Record<ComparisonPreview["differences"][number], string>;

function windowLabel({ start, end, sample_count }: Partition) {
  return `${start === end ? start : `${start} 至 ${end}`} · ${sample_count} 个样本`;
}

function rankIC(metric: Metric) {
  if (metric.rank_ic !== null) return metric.rank_ic.toFixed(4);
  return metric.unavailable_reason === "insufficient_pairs" ? "配对不足" : "目标或预测为常量";
}

function SideEvidence({ side, title, showMetrics }: { side: Side; title: string; showMetrics: boolean }) {
  const id = useId();
  const [showReferences, setShowReferences] = useState(false);
  const { report, receipt, parameters } = side;
  const audit = report.leakage_audit;
  const facts = [
    ["模型规格", `Ridge · α ${parameters.alpha} · ${parameters.fit_intercept ? "拟合截距" : "不拟合截距"} · 种子 ${side.random_seed}`],
    ["训练窗口", windowLabel(report.training)],
    ["开发验证窗口", windowLabel(report.validation)],
    ["锁定测试窗口", windowLabel(report.locked_test)],
    ["泄漏检查", `清除 ${audit.purged_training_samples} 个样本 · 隔离 ${audit.separation_sessions} 个会话`],
    ["交易成本", "暂无交易成本证据"],
  ];
  const references = [
    ["锁定的数据集", receipt.dataset_id],
    ["验证标签数据集", report.labeled_validation_dataset_id],
    ["特征", report.feature_fields.join("、")],
    ["标签定义摘要", receipt.label_definition_hash],
    ["模型规格摘要", receipt.model_spec_hash],
    ["模型摘要", report.model_hash],
    ["预测表摘要", report.prediction_hash],
    ["训练和预测文件校验值", report.baseline_artifact_hash],
    ["开发验证文件校验值", side.validation_artifact_hash],
    ["开发验证清单摘要", side.validation_manifest_hash],
    ["源码环境摘要", receipt.source_identity],
    ["切分计划摘要", receipt.split_plan_hash],
    ["锁定测试范围摘要", receipt.holdout_scope_reference],
    ["锁定测试成员摘要", receipt.holdout_membership_hash],
  ];
  return (
    <Card role="region" aria-label={title} className="min-w-0">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <Button asChild variant="link" className="h-auto max-w-full justify-start whitespace-normal break-all px-0 text-left">
          <Link href={`/tasks/runs?operation=model.validate&runId=${side.validation_run_id}#run-detail`}>
            {side.experiment_name}
          </Link>
        </Button>
      </CardHeader>
      <CardContent layout="stack" spacing="compact">
        <dl className="grid gap-2 text-sm">
          {facts.map(([label, value]) => (
            <div key={label}><dt className="text-muted-foreground">{label}</dt><dd>{value}</dd></div>
          ))}
        </dl>
        {showMetrics ? (
          <PagedItems items={report.session_metrics} label="逐会话统计">{(visible) => (
            <Table aria-label={`${title}的独立逐会话统计`}>
              <TableColumns columns={["会话", "配对", "Rank IC"]} />
              <TableBody>{visible.map((metric) => (
                <TableRow key={metric.session}><TableCell>{metric.session}</TableCell><TableCell>{metric.paired_rows}</TableCell><TableCell>{rankIC(metric)}</TableCell></TableRow>
              ))}</TableBody>
            </Table>
          )}</PagedItems>
        ) : null}
        <Button type="button" variant="outline" className="self-start" aria-expanded={showReferences} aria-controls={id}
          onClick={() => setShowReferences((open) => !open)}>
          {showReferences ? "收起技术证据" : "固定技术证据"}
        </Button>
        <dl id={id} hidden={!showReferences} className={showReferences ? "grid gap-2 text-sm" : undefined}>
          {references.map(([label, value]) => (
            <div key={label}><dt className="text-muted-foreground">{label}</dt><dd className="break-all font-mono text-xs">{value}</dd></div>
          ))}
        </dl>
      </CardContent>
    </Card>
  );
}

export function ComparisonEvidence({ value }: { value: ComparisonPreview }) {
  const comparable = value.differences.length === 0;
  return (
    <Card>
      <CardHeading title="开发验证对照" />
      <CardContent layout="stack">
        <Alert>
          <AlertTitle>{comparable ? "开发验证口径一致" : "当前口径不可直接比较"}</AlertTitle>
          <AlertDescription>
            {comparable ? "按相同会话并列展示开发验证的 Rank IC。" : (
              <ul className="list-disc pl-4">{value.differences.map((reason) => (
                <li key={reason}>{differenceLabels[reason]}</li>
              ))}</ul>
            )}
          </AlertDescription>
        </Alert>
        <div className="grid min-w-0 gap-4 md:grid-cols-2">
          <SideEvidence side={value.baseline} title="基线" showMetrics={!comparable} />
          <SideEvidence side={value.candidate} title="候选" showMetrics={!comparable} />
        </div>
        {comparable ? (
          <PagedItems items={value.baseline.report.session_metrics} label="同口径逐会话统计">{(visible, offset) => (
            <Table aria-label="同口径逐会话统计">
              <TableColumns columns={["会话", "配对", "基线 Rank IC", "候选 Rank IC"]} />
              <TableBody>{visible.map((metric, index) => (
                <TableRow key={metric.session}>
                  <TableCell>{metric.session}</TableCell><TableCell>{metric.paired_rows}</TableCell>
                  <TableCell>{rankIC(metric)}</TableCell><TableCell>{rankIC(value.candidate.report.session_metrics[offset + index])}</TableCell>
                </TableRow>
              ))}</TableBody>
            </Table>
          )}</PagedItems>
        ) : null}
        <p className="text-sm text-muted-foreground">
          当前证据来自单个开发折，完整可靠度证据不足。锁定测试只展示范围和成员摘要。
        </p>
      </CardContent>
    </Card>
  );
}
