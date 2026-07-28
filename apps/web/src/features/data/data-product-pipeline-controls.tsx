"use client";

import { DatabaseZap, GitBranch } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { DataPipelineLineageRead } from "@/types/data-products";

import { formatDateTime } from "./data-format";

function consumerStatusLabel(status: string) {
  if (status === "completed" || status === "succeeded" || status === "ready") {
    return "已完成";
  }
  if (status === "review") {
    return "需审阅";
  }
  if (status === "running") {
    return "运行中";
  }
  if (status === "failed") {
    return "失败";
  }
  return status;
}

function consumerTypeLabel(consumerType: string) {
  if (consumerType === "research_run") {
    return "研究运行";
  }
  if (consumerType === "risk_snapshot") {
    return "风险快照";
  }
  if (consumerType === "performance_daily") {
    return "日度绩效";
  }
  if (consumerType === "backtest_run") {
    return "事件回测";
  }
  if (consumerType === "rebalance_proposal") {
    return "再平衡建议";
  }
  if (consumerType === "order_plan") {
    return "订单草稿";
  }
  return consumerType;
}

export type PipelineDraft = {
  mode: "incremental" | "backfill";
  providerCode: "tushare" | "akshare";
  symbols: string;
  start: string;
  end: string;
};

type PipelineRunFormProps = {
  disabled: boolean;
  draft: PipelineDraft;
  onChange: (draft: PipelineDraft) => void;
  onSubmit: () => void;
  providerOrder: string[];
  requiresSymbols: boolean;
};

export function PipelineRunForm({
  disabled,
  draft,
  onChange,
  onSubmit,
  providerOrder,
  requiresSymbols,
}: PipelineRunFormProps) {
  const availableProviders = providerOrder.filter(
    (provider): provider is PipelineDraft["providerCode"] =>
      provider === "tushare" || provider === "akshare",
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">从数据源获取并发布</CardTitle>
        <CardDescription>
          provider 原始响应先写入不可变 RawObject，再标准化为 Parquet、执行质量门并发布 Snapshot。
        </CardDescription>
      </CardHeader>
      <CardContent>
        <FieldGroup
          className={`grid gap-4 md:grid-cols-2 ${
            requiresSymbols ? "xl:grid-cols-5" : "xl:grid-cols-4"
          }`}
        >
          <Field>
            <FieldLabel htmlFor="data-product-run-mode">获取模式</FieldLabel>
            <Select
              onValueChange={(value) =>
                onChange({
                  ...draft,
                  mode: value as PipelineDraft["mode"],
                })
              }
              value={draft.mode}
            >
              <SelectTrigger id="data-product-run-mode">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="incremental">增量同步</SelectItem>
                  <SelectItem value="backfill">历史回补</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
          </Field>
          <Field>
            <FieldLabel htmlFor="data-product-provider">数据源</FieldLabel>
            <Select
              onValueChange={(value) =>
                onChange({
                  ...draft,
                  providerCode: value as PipelineDraft["providerCode"],
                })
              }
              value={draft.providerCode}
            >
              <SelectTrigger id="data-product-provider">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  {availableProviders.map((provider) => (
                    <SelectItem key={provider} value={provider}>
                      {provider === "tushare" ? "TuShare" : "AKShare"}
                    </SelectItem>
                  ))}
                </SelectGroup>
              </SelectContent>
            </Select>
          </Field>
          {requiresSymbols ? (
            <Field>
              <FieldLabel htmlFor="data-product-symbols">证券代码</FieldLabel>
              <Input
                id="data-product-symbols"
                onChange={(event) => onChange({ ...draft, symbols: event.target.value })}
                placeholder="600000.SH, 000001.SZ"
                value={draft.symbols}
              />
              <FieldDescription>多个代码使用逗号分隔。</FieldDescription>
            </Field>
          ) : null}
          <Field>
            <FieldLabel htmlFor="data-product-start">开始日期</FieldLabel>
            <DatePicker
              aria-label="数据获取开始日期"
              id="data-product-start"
              onChange={(start) => onChange({ ...draft, start })}
              value={draft.start}
            />
            <FieldDescription>历史回补和首次增量同步必填。</FieldDescription>
          </Field>
          <Field>
            <FieldLabel htmlFor="data-product-end">结束日期</FieldLabel>
            <DatePicker
              aria-label="数据获取结束日期"
              id="data-product-end"
              onChange={(end) => onChange({ ...draft, end })}
              value={draft.end}
            />
          </Field>
        </FieldGroup>
      </CardContent>
      <CardFooter className="justify-end">
        <Button disabled={disabled} onClick={onSubmit}>
          <DatabaseZap data-icon="inline-start" />
          {disabled ? "正在创建" : "创建获取 Pipeline"}
        </Button>
      </CardFooter>
    </Card>
  );
}

type PipelineLineageDialogProps = {
  lineage: DataPipelineLineageRead | null;
  loading: boolean;
  onOpenChange: (open: boolean) => void;
  open: boolean;
};

export function PipelineLineageDialog({
  lineage,
  loading,
  onOpenChange,
  open,
}: PipelineLineageDialogProps) {
  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <DialogContent className="max-h-[85vh] max-w-4xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <GitBranch aria-hidden="true" />
            Pipeline 输入输出血缘
          </DialogTitle>
          <DialogDescription>
            核对 provider RawObject、canonical Parquet、Snapshot 与 Release 的不可变关联。
          </DialogDescription>
        </DialogHeader>
        {loading ? <p className="text-sm text-muted-foreground">正在加载血缘证据…</p> : null}
        {lineage ? (
          <div className="flex flex-col gap-5">
            <div className="flex flex-wrap gap-2">
              <StatusPill tone={lineage.raw_objects.length ? "ok" : "neutral"}>
                RawObject {lineage.raw_objects.length}
              </StatusPill>
              <StatusPill tone={lineage.partitions.length ? "ok" : "neutral"}>
                Parquet 分区 {lineage.partitions.length}
              </StatusPill>
              <StatusPill tone={lineage.snapshot_id ? "ok" : "neutral"}>
                Snapshot {lineage.snapshot_id ? "已生成" : "未生成"}
              </StatusPill>
              <StatusPill tone={lineage.consumers.length ? "ok" : "neutral"}>
                下游消费者 {lineage.consumers.length}
              </StatusPill>
            </div>
            <Card>
              <CardHeader>
                <CardTitle className="text-base">RawObject 输入</CardTitle>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Provider / API</TableHead>
                      <TableHead>对象</TableHead>
                      <TableHead className="text-right">记录 / 大小</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {lineage.raw_objects.map((rawObject) => (
                      <TableRow key={rawObject.id}>
                        <TableCell>
                          <p className="font-medium">{rawObject.provider_code}</p>
                          <p className="font-mono text-xs text-muted-foreground">
                            {String(rawObject.request_summary.api_name ?? "unknown")}
                          </p>
                        </TableCell>
                        <TableCell>
                          <p className="max-w-md truncate font-mono text-xs">
                            {rawObject.object_key}
                          </p>
                          <p className="font-mono text-xs text-muted-foreground">
                            sha256:{rawObject.sha256.slice(0, 16)}…
                          </p>
                        </TableCell>
                        <TableCell className="text-right tabular-nums">
                          {(rawObject.row_count ?? 0).toLocaleString("zh-CN")} /{" "}
                          {rawObject.size_bytes.toLocaleString("zh-CN")} B
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Canonical 与发布</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-col gap-3 text-sm">
                {lineage.partitions.map((partition) => (
                  <div className="flex flex-col gap-1" key={partition.id}>
                    <p className="font-mono text-xs">{partition.object_key}</p>
                    <p className="text-muted-foreground">
                      {partition.row_count.toLocaleString("zh-CN")} 行 ·{" "}
                      {partition.effective_start ?? "—"} 至 {partition.effective_end ?? "—"} ·
                      输入 {partition.raw_object_ids.length} 个 RawObject
                    </p>
                  </div>
                ))}
                <p>
                  Snapshot：{" "}
                  <span className="font-mono text-xs">{lineage.snapshot_id ?? "尚未生成"}</span>
                </p>
                <p>Release：{lineage.release_aliases.join("、") || "未发布"}</p>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="text-base">下游消费者与影响范围</CardTitle>
              </CardHeader>
              <CardContent>
                {lineage.consumers.length ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>消费者</TableHead>
                        <TableHead>状态</TableHead>
                        <TableHead>创建时间</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {lineage.consumers.map((consumer) => (
                        <TableRow key={`${consumer.consumer_type}-${consumer.consumer_id}`}>
                          <TableCell>
                            <p className="font-medium">{consumer.name}</p>
                            <p className="font-mono text-xs text-muted-foreground">
                              {consumerTypeLabel(consumer.consumer_type)} ·{" "}
                              {consumer.consumer_id.slice(0, 12)}
                            </p>
                          </TableCell>
                          <TableCell>
                            <StatusPill
                              tone={
                                consumer.status === "completed" ||
                                consumer.status === "succeeded" ||
                                consumer.status === "ready"
                                  ? "ok"
                                  : consumer.status === "failed"
                                    ? "failed"
                                    : consumer.status === "running" ||
                                        consumer.status === "review"
                                      ? "degraded"
                                      : "neutral"
                              }
                            >
                              {consumerStatusLabel(consumer.status)}
                            </StatusPill>
                          </TableCell>
                          <TableCell>{formatDateTime(consumer.created_at)}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    尚无研究、风险、绩效或交易流程消费该 Snapshot。
                  </p>
                )}
              </CardContent>
            </Card>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
