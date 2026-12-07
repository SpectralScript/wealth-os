"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { FactGrid } from "@/components/ui/fact-grid";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { reviewPredictions, type PredictionReview } from "@/lib/api/prediction-research";

const formatRate = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

export function PredictionReviewWorkspace({ token }: { token: string }) {
  const id = useId();
  const [sampleDate, setSampleDate] = useState("");
  const [runs, setRuns] = useState("");
  const runIds = runs.trim().split(/[\s,，]+/).filter(Boolean);
  const validRuns = runIds.length >= 2 && runIds.length <= 8
    && new Set(runIds.map((run) => run.toLowerCase())).size === runIds.length
    && runIds.every((run) => uuid.test(run));
  const mutation = useMutation({
    mutationFn: (request: Parameters<typeof reviewPredictions>[1]) => reviewPredictions(token, request),
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mutation.isPending || !validRuns || !sampleDate) return;
    const fields = new FormData(event.currentTarget);
    mutation.mutate({ run_ids: runIds, sample_date: sampleDate,
      round_trip_cost_bps: Number(fields.get("cost")), max_positions: Number(fields.get("positions")) });
  }

  return <Card variant="inset">
    <CardHeader>
      <CardTitle>复核历史验证预测</CardTitle>
      <CardDescription>比较同一固定数据集和时间切分下的个股收益预测。模拟组合对成本后预测为正的入选证券等权配置。</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      <form onSubmit={submit} className="grid gap-4">
        <FieldGroup>
          <Field>
            <FieldLabel htmlFor={`${id}-runs`}>模型基线运行编号</FieldLabel>
            <Textarea id={`${id}-runs`} value={runs} onChange={(event) => setRuns(event.target.value)}
              disabled={mutation.isPending} maxLength={400} aria-describedby={`${id}-runs-help`} required />
            <FieldDescription id={`${id}-runs-help`}>从已完成的个股收益实验复制 2 至 8 个不同运行编号，每行一个。</FieldDescription>
          </Field>
          <FieldGroup className="grid gap-3 sm:grid-cols-3">
            <Field>
              <FieldLabel htmlFor={`${id}-date`}>验证截面日期</FieldLabel>
              <DatePicker id={`${id}-date`} aria-label="验证截面日期" value={sampleDate}
                onChange={setSampleDate} disabled={mutation.isPending} />
            </Field>
            <Field>
              <FieldLabel htmlFor={`${id}-cost`}>假设往返成本（基点）</FieldLabel>
              <Input id={`${id}-cost`} name="cost" type="number" min={0} max={10000} step="any"
                required disabled={mutation.isPending} />
            </Field>
            <Field>
              <FieldLabel htmlFor={`${id}-positions`}>最大持有数</FieldLabel>
              <Input id={`${id}-positions`} name="positions" type="number" min={1} max={64}
                defaultValue={10} required disabled={mutation.isPending} />
            </Field>
          </FieldGroup>
        </FieldGroup>
        <Button type="submit" className="w-fit" disabled={mutation.isPending || !validRuns || !sampleDate}>
          {mutation.isPending ? "正在复核" : "比较预测"}
        </Button>
      </form>
      {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
      {mutation.data ? <ReviewResult report={mutation.data} /> : null}
    </CardContent>
  </Card>;
}

function ReviewResult({ report }: { report: PredictionReview }) {
  const weight = new Map(report.simulated_weights.map((item) => [item.entity_id, item.weight]));
  const range = (low: number, high: number) => `${formatRate.format(low)} 至 ${formatRate.format(high)}`;
  return <section className="grid gap-3" aria-label="历史验证预测复核结果">
    <FactGrid facts={[
      { label: "验证截面", value: report.sample_date },
      { label: "预测周期", value: `${report.horizon} 个交易日` },
      { label: "模型数", value: report.prediction_hashes.length },
      { label: "模拟组合成本后预测", value: formatRate.format(report.portfolio_net_return) },
      { label: "组合成员情景区间", value: range(report.portfolio_member_low, report.portfolio_member_high) },
      { label: "现金权重", value: formatRate.format(report.cash_weight) },
    ]} />
    <p className="text-sm text-muted-foreground">模型情景收益依次为 {report.portfolio_scenarios.map((value) => formatRate.format(value)).join("、")}。采用前请人工复核样本外证据、成本和风险。</p>
    {report.portfolio_member_low < 0 ? <Alert>
      <AlertTitle>存在负收益情景</AlertTitle>
      <AlertDescription>有成员模型预计模拟组合扣除假设成本后仍可能亏损。</AlertDescription>
    </Alert> : null}
    <WorkspaceBoardTable label="证券历史预测与模拟权重" rows={report.rows} rowKey={(row) => row.entity_id}
      columns={[
        { id: "security", label: "证券", render: (row) => row.entity_id },
        { id: "gross", label: "成本前预测", numeric: true, render: (row) => formatRate.format(row.gross_return) },
        { id: "net", label: "成本后预测", numeric: true, render: (row) => formatRate.format(row.net_return) },
        { id: "scenarios", label: "成员情景区间", render: (row) => range(row.member_low, row.member_high) },
        { id: "uncertainty", label: "模型分歧", numeric: true, render: (row) => formatRate.format(row.member_disagreement) },
        { id: "weight", label: "模拟权重", numeric: true, render: (row) => formatRate.format(weight.get(row.entity_id) ?? 0) },
      ]} />
    <Button asChild size="sm" variant="outline" className="w-fit">
      <Link href="/research/projects">前往研究项目复核</Link>
    </Button>
  </section>;
}
