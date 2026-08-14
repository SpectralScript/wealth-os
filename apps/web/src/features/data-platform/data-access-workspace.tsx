"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  dataPlatformValueLabel,
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type { DataQueryCreate, DataQueryRead } from "@/types/data-platform";

type QueryForm = {
  assetKey: string;
  decisionTime: string;
  end: string;
  fields: string;
  limit: number;
  mode: "point_in_time" | "snapshot";
  purpose: "backtest" | "performance" | "research" | "risk" | "trading";
  semantics: string;
  snapshotId: string;
  start: string;
};

const initialForm: QueryForm = {
  assetKey: "cn_a_daily_bars",
  decisionTime: "2026-07-30T16:00",
  end: "2026-07-30T16:00",
  fields: "instrument_id,trade_date,open,high,low,close,volume",
  limit: 100,
  mode: "snapshot",
  purpose: "research",
  semantics: JSON.stringify(
    { adjustment: "raw", currency: "CNY", timezone: "Asia/Shanghai" },
    null,
    2,
  ),
  snapshotId: "",
  start: "2026-07-29T00:00",
};

export function DataAccessWorkspace() {
  const { notify } = useNotifications();
  const { client, isAuthenticated } = useDataPlatformClient();
  const [form, setForm] = useState(initialForm);
  const [formError, setFormError] = useState<string | null>(null);
  const [result, setResult] = useState<DataQueryRead | null>(null);
  const queryMutation = useMutation({
    mutationFn: (payload: DataQueryCreate) => client!.query(payload),
    onSuccess: (queryResult) => {
      setResult(queryResult);
      notify({
        message: `预览完成：返回 ${queryResult.row_count} 行，扫描 ${queryResult.scanned_bytes} 字节。`,
        variant: "success",
      });
    },
  });
  const lineage = useQuery({
    enabled: Boolean(client && result),
    queryFn: ({ signal }) =>
      client!.getLineage(
        {
          includeConsumers: true,
          maxNodes: 200,
          snapshotId: result!.snapshot_id,
        },
        signal,
      ),
    queryKey: dataPlatformQueryKeys.lineage(result?.snapshot_id ?? "unresolved", true),
  });
  const examples = useMemo(() => buildExamples(form), [form]);

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能预览和接入数据资产。</LoginRequiredState>;
  }

  function runPreview() {
    try {
      setFormError(null);
      queryMutation.mutate(buildQueryPayload(form));
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "查询表单无效。");
    }
  }

  async function copyExample(value: string, label: string) {
    await navigator.clipboard.writeText(value);
    notify({ message: `${label}示例已复制；示例不包含 access token。`, variant: "success" });
  }

  const consumers =
    lineage.data?.nodes.filter((node) => node.node_type === "consumer") ?? [];

  return (
    <DataPlatformWorkspaceFrame
      description="这里按指定的治理快照（DatasetSnapshot）、用途、时间范围和口径执行有界预览。查询只读取不可变 DatasetSnapshot/Release，不直接访问外部来源或传输响应。"
      title="查询与接入"
    >
      <Card>
        <CardHeader>
          <CardTitle>查询预览</CardTitle>
          <CardDescription>
            每次最多预览 100 行、16 个字段并扫描 64 MiB；只支持结构化条件，不执行任意 SQL。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {formError ? (
            <Alert variant="destructive">
              <AlertTitle>查询表单无效</AlertTitle>
              <AlertDescription>{formError}</AlertDescription>
            </Alert>
          ) : null}
          {queryMutation.isError ? (
            <DataPlatformErrorState error={queryMutation.error} />
          ) : null}
          <FieldGroup className="mt-4">
            <div className="grid gap-4 md:grid-cols-2">
              <TextField
                id="query-asset"
                label="数据资产标识"
                onChange={(assetKey) => setForm((current) => ({ ...current, assetKey }))}
                value={form.assetKey}
              />
              <TextField
                id="query-snapshot"
                label="治理快照 ID"
                onChange={(snapshotId) =>
                  setForm((current) => ({ ...current, snapshotId }))
                }
                value={form.snapshotId}
              />
              <SelectField
                id="query-purpose"
                label="用途"
                onChange={(purpose) =>
                  setForm((current) => ({
                    ...current,
                    purpose: purpose as QueryForm["purpose"],
                  }))
                }
                options={["research", "backtest", "risk", "performance", "trading"]}
                value={form.purpose}
              />
              <SelectField
                id="query-mode"
                label="查询模式"
                onChange={(mode) =>
                  setForm((current) => ({
                    ...current,
                    mode: mode as QueryForm["mode"],
                  }))
                }
                options={["snapshot", "point_in_time"]}
                value={form.mode}
              />
            </div>
            <div className="grid gap-4 md:grid-cols-3">
              <DateField
                id="query-start"
                label="范围开始"
                onChange={(start) => setForm((current) => ({ ...current, start }))}
                value={form.start}
              />
              <DateField
                id="query-end"
                label="范围结束"
                onChange={(end) => setForm((current) => ({ ...current, end }))}
                value={form.end}
              />
              <DateField
                id="query-decision-time"
                label="数据可见截止时间"
                onChange={(decisionTime) =>
                  setForm((current) => ({ ...current, decisionTime }))
                }
                value={form.decisionTime}
              />
            </div>
            <Field>
              <FieldLabel htmlFor="query-fields">字段（逗号分隔）</FieldLabel>
              <FieldDescription>请明确填写 1 至 16 个字段，不支持用 * 选择全部字段。</FieldDescription>
              <Input
                id="query-fields"
                onChange={(event) =>
                  setForm((current) => ({ ...current, fields: event.target.value }))
                }
                value={form.fields}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="query-semantics">数据口径 JSON</FieldLabel>
              <FieldDescription>复权方式、币种和时区等口径会写入查询回执，便于复现。</FieldDescription>
              <Textarea
                id="query-semantics"
                onChange={(event) =>
                  setForm((current) => ({ ...current, semantics: event.target.value }))
                }
                rows={5}
                value={form.semantics}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="query-limit">预览行数上限</FieldLabel>
              <Input
                id="query-limit"
                max={100}
                min={1}
                onChange={(event) =>
                  setForm((current) => ({
                    ...current,
                    limit: Math.min(100, Math.max(1, Number(event.target.value))),
                  }))
                }
                type="number"
                value={form.limit}
              />
            </Field>
            <Button
              disabled={queryMutation.isPending || !form.snapshotId.trim()}
              onClick={runPreview}
              type="button"
            >
              {queryMutation.isPending ? "正在预览" : "开始安全预览"}
            </Button>
          </FieldGroup>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>API 与 Python 示例</CardTitle>
          <CardDescription>
            示例已带上固定快照、数据口径和时间范围；访问凭证只从环境变量读取。
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 lg:grid-cols-2">
          <CodeExample
            code={examples.api}
            label="API"
            onCopy={() => copyExample(examples.api, "API")}
          />
          <CodeExample
            code={examples.python}
            label="Python"
            onCopy={() => copyExample(examples.python, "Python")}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>预览结果</CardTitle>
          <CardDescription>
            {result
              ? `治理快照 ${result.snapshot_id} · ${result.row_count} 行 · ${result.scanned_bytes} 字节`
              : "尚未执行查询。"}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {!result ? (
            <DataPlatformEmptyState title="没有预览结果">
              填写治理快照 ID 后开始安全预览。
            </DataPlatformEmptyState>
          ) : null}
          {result ? <PreviewTable result={result} /> : null}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>查询回执</CardTitle>
          <CardDescription>
            查询回执记录使用者、用途、数据版本、范围、口径、字段、校验值、质量状态和签名，方便审计与复现。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {result ? (
            <div className="grid gap-4 lg:grid-cols-2">
              <JsonEvidence
                value={{
                  consumer_id: result.receipt.consumer_id,
                  consumer_type: result.receipt.consumer_type,
                  degraded: result.receipt.degraded,
                  purpose: result.receipt.purpose,
                  quality_findings: result.receipt.quality_findings,
                  release_channel: result.receipt.release_channel,
                  release_generation: result.receipt.release_generation,
                  release_id: result.receipt.release_id,
                  snapshot_id: result.receipt.snapshot_id,
                }}
              />
              <JsonEvidence
                value={{
                  fields: result.receipt.selected_fields,
                  manifest_hash: result.receipt.manifest_hash,
                  query_hash: result.receipt.query_hash,
                  receipt_hash: result.receipt.receipt_hash,
                  result_hash: result.receipt.result_hash,
                  scope: result.receipt.scope,
                  semantics: result.receipt.semantics,
                  signature: result.receipt.signature,
                }}
              />
            </div>
          ) : (
            <DataPlatformEmptyState title="尚无查询回执">
              每次成功预览都会返回独立签名回执。
            </DataPlatformEmptyState>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>下游使用影响</CardTitle>
          <CardDescription>
            根据治理快照查看已登记的下游使用方，帮助判断版本变化可能影响哪些研究、策略或任务。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {lineage.isPending ? <p className="text-sm text-muted-foreground">正在加载影响…</p> : null}
          {lineage.isError ? (
            <DataPlatformErrorState error={lineage.error} onRetry={() => lineage.refetch()} />
          ) : null}
          {lineage.data && consumers.length === 0 ? (
            <DataPlatformEmptyState title="尚无下游使用记录">
              当前治理快照没有已登记的下游使用方。
            </DataPlatformEmptyState>
          ) : null}
          <div className="flex flex-wrap gap-2">
            {consumers.map((consumer) => (
              <Badge key={consumer.id} variant="outline">
                {consumer.label}
              </Badge>
            ))}
          </div>
        </CardContent>
      </Card>
    </DataPlatformWorkspaceFrame>
  );
}

function buildQueryPayload(form: QueryForm): DataQueryCreate {
  if (!form.assetKey.trim() || !form.snapshotId.trim()) {
    throw new Error("必须填写数据资产标识和治理快照 ID。");
  }
  const fields = form.fields
    .split(",")
    .map((field) => field.trim())
    .filter(Boolean);
  if (!fields.length || fields.length > 16 || fields.includes("*")) {
    throw new Error("请明确填写 1 至 16 个字段，不能使用 *。");
  }
  return {
    decision_time: new Date(form.decisionTime).toISOString(),
    limit: Math.min(100, form.limit),
    max_scan_bytes: 64 * 1024 * 1024,
    mode: form.mode,
    purpose: form.purpose,
    scope: {
      end: new Date(form.end).toISOString(),
      start: new Date(form.start).toISOString(),
    },
    selected_fields: fields,
    selector: {
      asset_key: form.assetKey.trim(),
      release_channel: form.purpose === "trading" ? "production" : "research",
      snapshot_id: form.snapshotId.trim(),
    },
    semantics: parseJsonObject(form.semantics),
  };
}

function buildExamples(form: QueryForm) {
  let payload: DataQueryCreate | null = null;
  try {
    payload = buildQueryPayload(form);
  } catch {
    payload = null;
  }
  const body = JSON.stringify(payload ?? { error: "请先完成有效查询表单" }, null, 2);
  const python =
    payload === null
      ? "# 请先完成有效查询表单"
      : `import json
import os
from datetime import datetime

from wealth_quant_data import DataClient, DataScope, QueryRequest, SnapshotSelector

client = DataClient(
    base_url=os.environ["WEALTH_QUANT_API_URL"],
    token=lambda: os.environ["WEALTH_QUANT_ACCESS_TOKEN"],
)
request = QueryRequest(
    selector=SnapshotSelector.snapshot(
        ${JSON.stringify(payload.selector.asset_key)},
        ${JSON.stringify(payload.selector.snapshot_id)},
        ${JSON.stringify(payload.selector.release_channel)},
    ),
    purpose=${JSON.stringify(payload.purpose)},
    scope=DataScope(
        start=datetime.fromisoformat(${JSON.stringify(payload.scope.start)}),
        end=datetime.fromisoformat(${JSON.stringify(payload.scope.end)}),
    ),
    decision_time=datetime.fromisoformat(${JSON.stringify(payload.decision_time)}),
    semantics=json.loads(r'''${JSON.stringify(payload.semantics)}'''),
    selected_fields=(${payload.selected_fields
      .map((field) => JSON.stringify(field))
      .join(", ")},),
    mode=${JSON.stringify(payload.mode)},
    limit=${payload.limit},
    max_scan_bytes=${payload.max_scan_bytes},
)
result = client.query(request)
print(result.receipt.receipt_hash)`;
  return {
    api: `curl -X POST "$WEALTH_QUANT_API_URL/api/v1/data/query" \\
  -H "Authorization: Bearer $WEALTH_QUANT_ACCESS_TOKEN" \\
  -H "Content-Type: application/json" \\
  --data '${body}'`,
    python,
  };
}

function PreviewTable({ result }: { result: DataQueryRead }) {
  return (
    <div className="overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow>
            {result.columns.map((column) => (
              <TableHead key={column}>{column}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {result.rows.map((row, index) => (
            <TableRow key={`${result.receipt.id}:${index}`}>
              {result.columns.map((column) => (
                <TableCell key={column}>{String(row[column] ?? "")}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {result.truncated ? (
        <p className="mt-2 text-sm text-amber-700">结果已按预览上限截断。</p>
      ) : null}
    </div>
  );
}

function CodeExample({
  code,
  label,
  onCopy,
}: {
  code: string;
  label: string;
  onCopy: () => void;
}) {
  return (
    <div className="min-w-0 rounded-lg border">
      <div className="flex items-center justify-between border-b p-3">
        <p className="font-medium">{label}</p>
        <Button onClick={onCopy} size="sm" type="button" variant="outline">
          复制 {label}
        </Button>
      </div>
      <pre className="max-h-96 overflow-auto p-4 text-xs">{code}</pre>
    </div>
  );
}

function TextField({
  id,
  label,
  onChange,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input id={id} onChange={(event) => onChange(event.target.value)} value={value} />
    </Field>
  );
}

function SelectField({
  id,
  label,
  onChange,
  options,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  options: string[];
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Select onValueChange={onChange} value={value}>
        <SelectTrigger id={id}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            {options.map((option) => (
              <SelectItem key={option} value={option}>
                {dataPlatformValueLabel(option)}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </Field>
  );
}

function DateField({
  id,
  label,
  onChange,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: string) => void;
  value: string;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input
        id={id}
        onChange={(event) => onChange(event.target.value)}
        type="datetime-local"
        value={value}
      />
    </Field>
  );
}

function parseJsonObject(value: string): Record<string, unknown> {
  const parsed = JSON.parse(value) as unknown;
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("查询口径必须是 JSON 对象。");
  }
  return parsed as Record<string, unknown>;
}
