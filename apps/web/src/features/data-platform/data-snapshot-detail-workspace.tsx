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
        message: `Fitness 评估完成：${evaluated.decision}。`,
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
        message: `${published.release.channel} generation ${published.release.generation} 已发布。`,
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
      setFormError(error instanceof Error ? error.message : "Fitness 表单无效。");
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
      description="查看 manifest 摘要、版本差异、适用性、下游影响和受控发布。"
      title={current ? `Snapshot · ${current.id}` : snapshotId}
    >
      {snapshot.isPending || assets.isPending ? (
        <LoadingState>正在加载 Snapshot…</LoadingState>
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
            <FactCard label="Snapshot 证据">
              <Badge variant={current.degraded ? "destructive" : "secondary"}>
                {current.degraded ? "degraded" : "完整"}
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
                {current.file_count} 文件 / {current.byte_count} bytes
              </p>
            </FactCard>
          </div>
          <Card>
            <CardHeader>
              <CardTitle>Manifest 摘要</CardTitle>
              <CardDescription>
                仅公开 hash 和结构摘要，不暴露对象存储 URI。
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 text-sm lg:grid-cols-2">
              <div className="flex flex-col gap-2">
                <p>Asset：{assetKey ?? current.data_asset_id}</p>
                <p>Contract v{current.data_contract_version}</p>
                <p>Schema：{current.schema_hash}</p>
                <p>As of：{formatDataPlatformDateTime(current.as_of)}</p>
              </div>
              <div className="break-all font-mono text-xs">
                <p>Manifest hash</p>
                <p>{current.manifest_hash}</p>
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>版本比较</CardTitle>
              <CardDescription>
                固定另一个 Snapshot ID，对比覆盖、质量、规模、schema 与 manifest。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <div className="flex flex-col gap-2 sm:flex-row">
                <Input
                  aria-label="对比 Snapshot ID"
                  onChange={(event) => setCompareId(event.target.value)}
                  placeholder="Snapshot UUID"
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
              <CardTitle>Release 历史</CardTitle>
              <CardDescription>
                Release channel/generation 与 Snapshot 完整性分别显示。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-2">
              {releases.isPending ? <LoadingState>正在加载 Release…</LoadingState> : null}
              {releases.isError ? <DataPlatformErrorState error={releases.error} /> : null}
              {(releases.data?.items ?? [])
                .filter((release) => release.snapshot_id === snapshotId)
                .map((release) => (
                  <div
                    className="flex flex-wrap items-center gap-3 rounded-lg border p-3 text-sm"
                    key={release.id}
                  >
                    <Badge>{release.channel}</Badge>
                    <span>generation {release.generation}</span>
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
              <CardTitle>下游消费者影响</CardTitle>
              <CardDescription>
                来自有界 lineage consumer 节点；没有权限时不降级为猜测。
              </CardDescription>
            </CardHeader>
            <CardContent>
              {lineage.isPending ? <LoadingState>正在加载消费者影响…</LoadingState> : null}
              {lineage.isError ? (
                <DataPlatformErrorState
                  error={lineage.error}
                  onRetry={() => lineage.refetch()}
                />
              ) : null}
              {lineage.data && consumerNodes.length === 0 ? (
                <DataPlatformEmptyState title="尚无下游消费者">
                  当前血缘窗口未记录消费者。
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
              <CardTitle>Fitness 与发布</CardTitle>
              <CardDescription>
                production 必须先评估真实范围与口径，再完成显式确认和 head CAS。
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
                    label="Release channel"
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
                    label="预期 head generation"
                    onChange={setExpectedGeneration}
                    value={expectedGeneration}
                  />
                  <NumberField
                    id="release-lock"
                    label="预期 head lock version"
                    onChange={setExpectedLockVersion}
                    value={expectedLockVersion}
                  />
                </div>
                <Field>
                  <FieldLabel htmlFor="release-reason">发布原因 key</FieldLabel>
                  <FieldDescription>使用稳定 snake_case，例如 daily_close_verified。</FieldDescription>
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
                    label="决策时点"
                    onChange={(decisionTime) =>
                      setFitnessForm((current) => ({ ...current, decisionTime }))
                    }
                    value={fitnessForm.decisionTime}
                  />
                </div>
                <Field>
                  <FieldLabel htmlFor="fitness-semantics">请求口径 JSON</FieldLabel>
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
                  评估 Fitness
                </Button>
                {fitness ? (
                  <Alert variant={fitness.decision === "allowed" ? "default" : "destructive"}>
                    <AlertTitle>Fitness：{fitness.decision}</AlertTitle>
                    <AlertDescription>
                      hash：{fitness.evaluation_hash}；degraded：
                      {fitness.degraded ? "是" : "否"}
                    </AlertDescription>
                  </Alert>
                ) : null}
                {channel === "production" ? (
                  <label className="flex items-start gap-2 rounded-lg border border-destructive/50 p-4 text-sm">
                    <Checkbox
                      checked={productionConfirmed}
                      onCheckedChange={(checked) => setProductionConfirmed(checked === true)}
                    />
                    <span>
                      我确认将此固定 Snapshot 发布到 production；覆盖、质量、Fitness
                      与下游影响均已复核。
                    </span>
                  </label>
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
                  {channel === "production" ? "确认发布到 production" : "发布到 research"}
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
                {option}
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
    throw new Error("请求口径必须是有效的 JSON object。");
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("请求口径必须是 JSON object。");
  }
  return parsed as Record<string, unknown>;
}
