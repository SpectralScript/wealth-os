"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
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
import { Textarea } from "@/components/ui/textarea";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  dataPlatformStatusLabel,
  dataPlatformValueLabel,
  formatDataPlatformDateTime,
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  AssetReleaseCreate,
  DatasetSnapshotRead,
  FitnessEvaluationCreate,
  FitnessEvaluationRead,
} from "@/types/data-platform";

type FitnessForm = {
  decisionTime: string;
  end: string;
  purpose: string;
  semantics: string;
  start: string;
};

export function DataSnapshotDetailWorkspace({ snapshotId }: { snapshotId: string }) {
  const { notify } = useNotifications();
  const queryClient = useQueryClient();
  const { client, isAuthenticated } = useDataPlatformClient();
  const [compareId, setCompareId] = useState("");
  const [comparisonTarget, setComparisonTarget] = useState("");
  const [channel, setChannel] = useState("research");
  const [publicationReason, setPublicationReason] = useState("");
  const [expectedGeneration, setExpectedGeneration] = useState(0);
  const [expectedLockVersion, setExpectedLockVersion] = useState(0);
  const [productionConfirmed, setProductionConfirmed] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [fitness, setFitness] = useState<FitnessEvaluationRead | null>(null);
  const [fitnessForm, setFitnessForm] = useState<FitnessForm>({
    decisionTime: "2026-07-30T16:00",
    end: "2026-07-30T16:00",
    purpose: "research",
    semantics: JSON.stringify({ adjustment: "raw", timezone: "Asia/Shanghai" }, null, 2),
    start: "2026-07-29T00:00",
  });
  const snapshot = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.getSnapshot(snapshotId, signal),
    queryKey: dataPlatformQueryKeys.snapshots.detail(snapshotId),
  });
  const assetQuery = { limit: 200 };
  const assets = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listAssets(assetQuery, signal),
    queryKey: dataPlatformQueryKeys.assets.list(assetQuery),
  });
  const assetKey = useMemo(
    () =>
      assets.data?.items.find((asset) => asset.id === snapshot.data?.data_asset_id)?.asset_key ??
      null,
    [assets.data?.items, snapshot.data?.data_asset_id],
  );
  const releasesQuery = { assetKey, limit: 100 };
  const releases = useQuery({
    enabled: Boolean(client && assetKey),
    queryFn: ({ signal }) => client!.listReleases(releasesQuery, signal),
    queryKey: dataPlatformQueryKeys.releases.list(releasesQuery),
  });
  const comparison = useQuery({
    enabled: Boolean(client && comparisonTarget),
    queryFn: ({ signal }) => client!.getSnapshot(comparisonTarget, signal),
    queryKey: dataPlatformQueryKeys.snapshots.detail(comparisonTarget || "unselected"),
  });
  const lineage = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) =>
      client!.getLineage({ includeConsumers: true, maxNodes: 200, snapshotId }, signal),
    queryKey: dataPlatformQueryKeys.lineage(snapshotId, true),
  });
  const fitnessMutation = useMutation({
    mutationFn: (payload: FitnessEvaluationCreate) =>
      client!.evaluateFitness(assetKey!, payload),
    onSuccess: (evaluated) => {
      setFitness(evaluated);
      notify({
        message: `用途适用性评估完成：${dataPlatformStatusLabel(evaluated.decision)}。`,
        variant: evaluated.decision === "allowed" ? "success" : "info",
      });
    },
  });
  const publishMutation = useMutation({
    mutationFn: (payload: AssetReleaseCreate) => client!.publishRelease(snapshotId, payload),
    onSuccess: (published) => {
      setExpectedGeneration(published.head_generation);
      setExpectedLockVersion(published.head_lock_version);
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.releases.all() });
      notify({
        message: `${dataPlatformValueLabel(published.release.channel)}第 ${published.release.generation} 代已发布。`,
        variant: "success",
      });
    },
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看和发布数据版本。</LoginRequiredState>;
  }

  function evaluateFitness() {
    if (!assetKey) {
      return;
    }
    try {
      setFormError(null);
      fitnessMutation.mutate(buildFitnessPayload(snapshotId, fitnessForm));
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "用途适用性表单无效。");
    }
  }

  function publish() {
    try {
      setFormError(null);
      const payload: AssetReleaseCreate = {
        channel,
        expected_generation: expectedGeneration,
        expected_lock_version: expectedLockVersion,
        publication_reason: publicationReason.trim(),
      };
      if (channel === "production") {
        if (!fitness) {
          return;
        }
        payload.confirmation = "publish_production";
        payload.expected_fitness_evaluation_hash = fitness.evaluation_hash;
        payload.fitness_evaluated_at = fitness.evaluated_at;
        payload.fitness = buildFitnessPayload(snapshotId, fitnessForm);
      }
      publishMutation.mutate(payload);
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "发布表单无效。");
    }
  }

  const current = snapshot.data;
  const consumerNodes = lineage.data?.nodes.filter((node) => node.node_type === "consumer") ?? [];

  return (
    <DataPlatformWorkspaceFrame
      actions={
        <Button asChild size="sm" variant="outline">
          <Link href={assetKey ? `/data/snapshots?asset=${assetKey}` : "/data/snapshots"}>
            返回版本目录
          </Link>
        </Button>
      }
      description="这里核对一份数据资产治理快照（DatasetSnapshot）的契约、覆盖范围、质量、规模和校验值，并比较版本、评估用途、查看下游影响或发布。"
      title={current ? `治理快照 · ${current.id}` : snapshotId}
    >
      {snapshot.isPending || assets.isPending ? (
        <LoadingState>正在加载数据资产治理快照…</LoadingState>
      ) : null}
      {snapshot.isError || assets.isError ? (
        <DataPlatformErrorState
          error={snapshot.error ?? assets.error}
          onRetry={() => {
            void snapshot.refetch();
            void assets.refetch();
          }}
        />
      ) : null}
      {current ? (
        <>
          <div className="grid gap-4 lg:grid-cols-4">
            <FactCard label="快照状态">
              <Badge variant={current.degraded ? "destructive" : "secondary"}>
                {current.degraded ? "降级" : "完整"}
              </Badge>
            </FactCard>
            <FactCard label="覆盖">
              <JsonEvidence value={current.coverage} />
            </FactCard>
            <FactCard label="质量">
              <JsonEvidence value={current.quality_summary} />
            </FactCard>
            <FactCard label="规模">
              <p>{current.row_count} 行</p>
              <p className="text-xs text-muted-foreground">
                {current.file_count} 个文件 / {current.byte_count} 字节
              </p>
            </FactCard>
          </div>
          <Card>
            <CardHeader>
              <CardTitle>版本清单摘要</CardTitle>
              <CardDescription>
                这里只显示校验值和结构摘要，不展示底层存储地址。
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 text-sm lg:grid-cols-2">
              <div className="flex flex-col gap-2">
                <p>数据资产：{assetKey ?? current.data_asset_id}</p>
                <p>字段约定 v{current.data_contract_version}</p>
                <p>字段结构校验值：{current.schema_hash}</p>
                <p>数据截止时间：{formatDataPlatformDateTime(current.as_of)}</p>
              </div>
              <div className="break-all font-mono text-xs">
                <p>版本清单校验值</p>
                <p>{current.manifest_hash}</p>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>版本比较</CardTitle>
              <CardDescription>
                输入另一份 DatasetSnapshot ID，对比覆盖范围、质量、规模、字段结构和版本清单校验值。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="flex flex-col gap-2 sm:flex-row">
                <Input
                  aria-label="对比快照 ID"
                  onChange={(event) => setCompareId(event.target.value)}
                  placeholder="治理快照 UUID"
                  value={compareId}
                />
                <Button
                  disabled={!compareId.trim()}
                  onClick={() => setComparisonTarget(compareId.trim())}
                  type="button"
                  variant="outline"
                >
                  加载对比
                </Button>
              </div>
              {comparison.isPending && comparisonTarget ? (
                <LoadingState>正在加载对比版本…</LoadingState>
              ) : null}
              {comparison.isError ? (
                <DataPlatformErrorState
                  error={comparison.error}
                  onRetry={() => comparison.refetch()}
                />
              ) : null}
              {comparison.data ? (
                <SnapshotComparison current={current} target={comparison.data} />
              ) : null}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>发布历史</CardTitle>
              <CardDescription>
                每次发布记录渠道和代次；发布状态与治理快照本身是否完整分开判断。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              {releases.isPending ? <LoadingState>正在加载发布历史…</LoadingState> : null}
              {releases.isError ? <DataPlatformErrorState error={releases.error} /> : null}
              {(releases.data?.items ?? [])
                .filter((release) => release.snapshot_id === snapshotId)
                .map((release) => (
                  <div
                    className="flex flex-wrap items-center gap-3 rounded-lg border p-3 text-sm"
                    key={release.id}
                  >
                    <Badge>{dataPlatformValueLabel(release.channel)}</Badge>
                    <span>第 {release.generation} 代</span>
                    <span>{release.publication_reason}</span>
                    <span className="text-muted-foreground">
                      {formatDataPlatformDateTime(release.published_at)}
                    </span>
                  </div>
                ))}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>下游使用影响</CardTitle>
              <CardDescription>
                显示已登记使用这份快照的研究、策略或任务；没有权限时会明确提示，不会猜测。
              </CardDescription>
            </CardHeader>
            <CardContent>
              {lineage.isPending ? <LoadingState>正在加载下游影响…</LoadingState> : null}
              {lineage.isError ? (
                <DataPlatformErrorState
                  error={lineage.error}
                  onRetry={() => lineage.refetch()}
                />
              ) : null}
              {lineage.data && consumerNodes.length === 0 ? (
                <DataPlatformEmptyState title="尚无下游使用记录">
                  当前来源链路中没有已登记的下游使用方。
                </DataPlatformEmptyState>
              ) : null}
              <div className="flex flex-wrap gap-2">
                {consumerNodes.map((node) => (
                  <Badge key={node.id} variant="outline">
                    {node.label}
                  </Badge>
                ))}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>用途适用性与发布</CardTitle>
              <CardDescription>
                发布到生产环境前，必须按真实用途、范围和数据口径完成评估，并明确确认下游影响。
              </CardDescription>
            </CardHeader>
            <CardContent>
              {formError ? (
                <Alert className="mb-4" variant="destructive">
                  <AlertTitle>发布表单无效</AlertTitle>
                  <AlertDescription>{formError}</AlertDescription>
                </Alert>
              ) : null}
              {(fitnessMutation.isError || publishMutation.isError) ? (
                <DataPlatformErrorState
                  error={fitnessMutation.error ?? publishMutation.error}
                />
              ) : null}
              <FieldGroup>
                <div className="grid gap-4 lg:grid-cols-3">
                  <SelectField
                    id="release-channel"
                    label="发布渠道"
                    onChange={(value) => {
                      setChannel(value);
                      setFitnessForm((current) => ({ ...current, purpose: value === "production" ? "trading" : "research" }));
                      setProductionConfirmed(false);
                    }}
                    options={["research", "production"]}
                    value={channel}
                  />
                  <NumberField
                    id="release-generation"
                    label="当前发布代次"
                    onChange={setExpectedGeneration}
                    value={expectedGeneration}
                  />
                  <NumberField
                    id="release-lock"
                    label="并发控制版本"
                    onChange={setExpectedLockVersion}
                    value={expectedLockVersion}
                  />
                </div>
                <Field>
                  <FieldLabel htmlFor="release-reason">发布原因标识</FieldLabel>
                  <FieldDescription>请使用稳定的 snake_case 标识，例如 daily_close_verified。</FieldDescription>
                  <Input
                    id="release-reason"
                    onChange={(event) => setPublicationReason(event.target.value)}
                    value={publicationReason}
                  />
                </Field>
                <div className="grid gap-4 md:grid-cols-3">
                  <DateField
                    id="fitness-start"
                    label="范围开始"
                    onChange={(start) => setFitnessForm((current) => ({ ...current, start }))}
                    value={fitnessForm.start}
                  />
                  <DateField
                    id="fitness-end"
                    label="范围结束"
                    onChange={(end) => setFitnessForm((current) => ({ ...current, end }))}
                    value={fitnessForm.end}
                  />
                  <DateField
                    id="fitness-decision"
                    label="数据可见截止时间"
                    onChange={(decisionTime) =>
                      setFitnessForm((current) => ({ ...current, decisionTime }))
                    }
                    value={fitnessForm.decisionTime}
                  />
                </div>
                <Field>
                  <FieldLabel htmlFor="fitness-semantics">数据口径 JSON</FieldLabel>
                  <Textarea
                    id="fitness-semantics"
                    onChange={(event) =>
                      setFitnessForm((current) => ({
                        ...current,
                        semantics: event.target.value,
                      }))
                    }
                    rows={4}
                    value={fitnessForm.semantics}
                  />
                </Field>
                <Button
                  disabled={!assetKey || fitnessMutation.isPending}
                  onClick={evaluateFitness}
                  type="button"
                  variant="outline"
                >
                  评估是否适用
                </Button>
                {fitness ? (
                  <Alert variant={fitness.decision === "allowed" ? "default" : "destructive"}>
                    <AlertTitle>
                      适用性结论：{dataPlatformStatusLabel(fitness.decision)}
                    </AlertTitle>
                    <AlertDescription>
                      评估校验值：{fitness.evaluation_hash}；是否降级：
                      {fitness.degraded ? "是" : "否"}
                    </AlertDescription>
                  </Alert>
                ) : null}
                {channel === "production" ? (
                  <div className="flex items-start gap-2 rounded-lg border border-destructive/50 p-4 text-sm">
                    <Checkbox
                      checked={productionConfirmed}
                      id="production-release-confirmation"
                      onCheckedChange={(checked) => setProductionConfirmed(checked === true)}
                    />
                    <FieldLabel htmlFor="production-release-confirmation">
                      我确认将这份数据资产治理快照发布为生产版；覆盖范围、质量、用途适用性和下游影响均已复核。
                    </FieldLabel>
                  </div>
                ) : null}
                <Button
                  disabled={
                    !publicationReason.trim() ||
                    publishMutation.isPending ||
                    (channel === "production" &&
                      (!productionConfirmed || fitness?.decision !== "allowed"))
                  }
                  onClick={publish}
                  type="button"
                  variant={channel === "production" ? "destructive" : "default"}
                >
                  {channel === "production" ? "确认发布为生产版" : "发布为研究版"}
                </Button>
              </FieldGroup>
            </CardContent>
          </Card>
        </>
      ) : null}
    </DataPlatformWorkspaceFrame>
  );
}

function buildFitnessPayload(
  snapshotId: string,
  form: FitnessForm,
): FitnessEvaluationCreate {
  return {
    decision_time: new Date(form.decisionTime).toISOString(),
    purpose: form.purpose,
    requested_semantics: parseJsonObject(form.semantics),
    scope: {
      end: new Date(form.end).toISOString(),
      start: new Date(form.start).toISOString(),
    },
    snapshot_id: snapshotId,
  };
}

function SnapshotComparison({
  current,
  target,
}: {
  current: DatasetSnapshotRead;
  target: DatasetSnapshotRead;
}) {
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <JsonEvidence
        value={{
          coverage: current.coverage,
          degraded: current.degraded,
          manifest_hash: current.manifest_hash,
          quality: current.quality_summary,
          row_count: current.row_count,
          schema_hash: current.schema_hash,
          snapshot_id: current.id,
        }}
      />
      <JsonEvidence
        value={{
          coverage: target.coverage,
          degraded: target.degraded,
          manifest_hash: target.manifest_hash,
          quality: target.quality_summary,
          row_count: target.row_count,
          schema_hash: target.schema_hash,
          snapshot_id: target.id,
        }}
      />
    </div>
  );
}

function FactCard({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{label}</CardTitle>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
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

function NumberField({
  id,
  label,
  onChange,
  value,
}: {
  id: string;
  label: string;
  onChange: (value: number) => void;
  value: number;
}) {
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Input
        id={id}
        min={0}
        onChange={(event) => onChange(Number(event.target.value))}
        type="number"
        value={value}
      />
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
  let parsed: unknown;
  try {
    parsed = JSON.parse(value) as unknown;
  } catch {
    throw new Error("数据口径必须是有效的 JSON 对象。");
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("数据口径必须是 JSON 对象。");
  }
  return parsed as Record<string, unknown>;
}
