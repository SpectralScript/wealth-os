"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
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
import { useNotifications } from "@/components/ui/notification";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type { DataSourceCatalogRead, DataSourceUpdate } from "@/types/data-platform";

type SourceFormState = {
  config: string;
  credentialRef: string;
  enabled: boolean;
  environment: string;
  name: string;
  quotaPolicy: string;
};

export function DataSourceDetailWorkspace({ sourceId }: { sourceId: string }) {
  const { notify } = useNotifications();
  const queryClient = useQueryClient();
  const { client, isAuthenticated } = useDataPlatformClient();
  const [form, setForm] = useState<SourceFormState | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const sourceQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.getSource(sourceId, signal),
    queryKey: dataPlatformQueryKeys.sources.detail(sourceId),
  });
  const streamsQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listSourceStreams(sourceId, signal),
    queryKey: dataPlatformQueryKeys.sources.streams(sourceId),
  });
  const updateMutation = useMutation({
    mutationFn: (payload: DataSourceUpdate) => client!.updateSource(sourceId, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(dataPlatformQueryKeys.sources.detail(sourceId), updated);
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.sources.all() });
      notify({ message: "Source 配置已保存。请执行健康检查确认运行状态。", variant: "success" });
    },
  });
  const healthMutation = useMutation({
    mutationFn: () => client!.runSourceHealthCheck(sourceId, {}),
    onSuccess: (result) => {
      void queryClient.invalidateQueries({
        queryKey: dataPlatformQueryKeys.sources.detail(sourceId),
      });
      void queryClient.invalidateQueries({
        queryKey: dataPlatformQueryKeys.sources.streams(sourceId),
      });
      notify({
        message: `健康检查已完成，共返回 ${result.results.length} 条检查证据。`,
        variant: "success",
      });
    },
  });

  useEffect(() => {
    if (sourceQuery.data && form === null) {
      setForm(sourceFormState(sourceQuery.data));
    }
  }, [form, sourceQuery.data]);

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看目标 Source 详情。</LoginRequiredState>;
  }

  function submitUpdate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form || !sourceQuery.data) {
      return;
    }
    try {
      const payload: DataSourceUpdate = {
        config: parseJsonObject(form.config, "非敏感配置"),
        enabled: form.enabled,
        environment: form.environment,
        expected_lock_version: sourceQuery.data.source.lock_version,
        name: form.name.trim(),
        quota_policy: parseJsonObject(form.quotaPolicy, "额度政策"),
      };
      if (form.credentialRef.trim()) {
        payload.credential_ref = form.credentialRef.trim();
      }
      setFormError(null);
      updateMutation.mutate(payload);
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "配置格式无效。");
    }
  }

  return (
    <DataPlatformWorkspaceFrame
      actions={
        <Button asChild size="sm" variant="outline">
          <Link href="/data/sources">返回来源目录</Link>
        </Button>
      }
      description="查看 Stream、健康、额度、依赖资产和可恢复配置动作。"
      title={sourceQuery.data?.source.name ?? sourceId}
    >
      {sourceQuery.isPending ? <LoadingState>正在加载 Source 详情…</LoadingState> : null}
      {sourceQuery.isError ? (
        <DataPlatformErrorState
          error={sourceQuery.error}
          onRetry={() => void sourceQuery.refetch()}
        />
      ) : null}
      {sourceQuery.data ? (
        <>
          <SourceOverview source={sourceQuery.data} />
          <Card>
            <CardHeader>
              <CardTitle>Stream、健康与依赖资产</CardTitle>
              <CardDescription>
                依赖资产按 Stream capability 与 active MaterializationDefinition 计算；不把 Source
                全局标为主源或备源。
              </CardDescription>
            </CardHeader>
            <CardContent>
              {streamsQuery.isPending ? <LoadingState>正在加载 Stream…</LoadingState> : null}
              {streamsQuery.isError ? (
                <DataPlatformErrorState
                  error={streamsQuery.error}
                  onRetry={() => void streamsQuery.refetch()}
                />
              ) : null}
              {streamsQuery.data?.length === 0 ? (
                <DataPlatformEmptyState title="尚无 SourceStream">
                  当前 Source 尚未绑定可执行 Stream。
                </DataPlatformEmptyState>
              ) : null}
              {streamsQuery.data && streamsQuery.data.length > 0 ? (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Stream</TableHead>
                      <TableHead>健康</TableHead>
                      <TableHead>限额覆盖</TableHead>
                      <TableHead>依赖资产</TableHead>
                      <TableHead>最近 schema 检查</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {streamsQuery.data.map(({ dependent_asset_keys: assets, source_stream: stream }) => (
                      <TableRow key={stream.id}>
                        <TableCell>
                          <p>{stream.stream_key}</p>
                          <p className="font-mono text-xs text-muted-foreground">
                            r{stream.stream_revision}
                          </p>
                        </TableCell>
                        <TableCell>
                          <DataPlatformStatus status={stream.health_status} />
                        </TableCell>
                        <TableCell>
                          <JsonEvidence value={stream.rate_limit_override} />
                        </TableCell>
                        <TableCell>
                          <div className="flex flex-wrap gap-2">
                            {assets.length ? (
                              assets.map((assetKey) => (
                                <Badge key={assetKey} variant="outline">
                                  {assetKey}
                                </Badge>
                              ))
                            ) : (
                              <Badge variant="secondary">无 active 依赖</Badge>
                            )}
                          </div>
                        </TableCell>
                        <TableCell>
                          {formatDataPlatformDateTime(stream.last_schema_probe_at)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              ) : null}
            </CardContent>
          </Card>
          {form ? (
            <Card>
              <CardHeader>
                <CardTitle>运行配置</CardTitle>
                <CardDescription>
                  只显示非敏感配置。凭证字段永不回显，留空表示保持当前绑定。
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-4">
                {formError ? (
                  <Alert variant="destructive">
                    <AlertTitle>配置格式无效</AlertTitle>
                    <AlertDescription>{formError}</AlertDescription>
                  </Alert>
                ) : null}
                {updateMutation.isError ? (
                  <DataPlatformErrorState error={updateMutation.error} />
                ) : null}
                {healthMutation.isError ? (
                  <DataPlatformErrorState error={healthMutation.error} />
                ) : null}
                <form onSubmit={submitUpdate}>
                  <FieldGroup>
                    <div className="grid gap-4 md:grid-cols-2">
                      <Field>
                        <FieldLabel htmlFor="source-name">名称</FieldLabel>
                        <Input
                          disabled={!sourceQuery.data.allowed_actions.includes("update")}
                          id="source-name"
                          onChange={(event) =>
                            setForm((current) =>
                              current ? { ...current, name: event.target.value } : current,
                            )
                          }
                          value={form.name}
                        />
                      </Field>
                      <Field>
                        <FieldLabel htmlFor="source-environment">环境</FieldLabel>
                        <Select
                          disabled={!sourceQuery.data.allowed_actions.includes("update")}
                          onValueChange={(value) =>
                            setForm((current) =>
                              current ? { ...current, environment: value } : current,
                            )
                          }
                          value={form.environment}
                        >
                          <SelectTrigger id="source-environment">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectGroup>
                              <SelectItem value="development">development</SelectItem>
                              <SelectItem value="test">test</SelectItem>
                              <SelectItem value="staging">staging</SelectItem>
                              <SelectItem value="production">production</SelectItem>
                            </SelectGroup>
                          </SelectContent>
                        </Select>
                      </Field>
                    </div>
                    <Field>
                      <FieldLabel htmlFor="source-config">非敏感配置 JSON</FieldLabel>
                      <Textarea
                        disabled={!sourceQuery.data.allowed_actions.includes("update")}
                        id="source-config"
                        onChange={(event) =>
                          setForm((current) =>
                            current ? { ...current, config: event.target.value } : current,
                          )
                        }
                        rows={6}
                        value={form.config}
                      />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor="source-quota">额度政策 JSON</FieldLabel>
                      <Textarea
                        disabled={!sourceQuery.data.allowed_actions.includes("update")}
                        id="source-quota"
                        onChange={(event) =>
                          setForm((current) =>
                            current ? { ...current, quotaPolicy: event.target.value } : current,
                          )
                        }
                        rows={4}
                        value={form.quotaPolicy}
                      />
                    </Field>
                    <Field>
                      <FieldLabel htmlFor="source-credential">新的 vault 凭证引用</FieldLabel>
                      <Input
                        autoComplete="new-password"
                        disabled={!sourceQuery.data.allowed_actions.includes("update_credentials")}
                        id="source-credential"
                        onChange={(event) =>
                          setForm((current) =>
                            current ? { ...current, credentialRef: event.target.value } : current,
                          )
                        }
                        placeholder={
                          sourceQuery.data.source.credential_configured
                            ? "已配置；留空保持不变"
                            : "vault://mount/path"
                        }
                        type="password"
                        value={form.credentialRef}
                      />
                    </Field>
                    <Field orientation="horizontal">
                      <Checkbox
                        checked={form.enabled}
                        disabled={!sourceQuery.data.allowed_actions.includes("update")}
                        id="source-enabled"
                        onCheckedChange={(checked) =>
                          setForm((current) =>
                            current ? { ...current, enabled: checked === true } : current,
                          )
                        }
                      />
                      <FieldLabel htmlFor="source-enabled">启用该 Source</FieldLabel>
                    </Field>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        disabled={
                          !sourceQuery.data.allowed_actions.includes("update") ||
                          updateMutation.isPending
                        }
                        type="submit"
                      >
                        {updateMutation.isPending ? "正在保存" : "保存配置"}
                      </Button>
                      <Button
                        disabled={
                          !sourceQuery.data.allowed_actions.includes("health_check") ||
                          healthMutation.isPending
                        }
                        onClick={() => healthMutation.mutate()}
                        type="button"
                        variant="outline"
                      >
                        {healthMutation.isPending ? "正在检查" : "执行健康检查"}
                      </Button>
                    </div>
                  </FieldGroup>
                </form>
              </CardContent>
            </Card>
          ) : null}
        </>
      ) : null}
    </DataPlatformWorkspaceFrame>
  );
}

function SourceOverview({ source }: { source: DataSourceCatalogRead }) {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card>
        <CardHeader>
          <CardTitle>连接身份</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 text-sm">
          <p>Source key：{source.source.source_key}</p>
          <p>
            Connector：{source.source.connector_code} r{source.source.connector_revision}
          </p>
          <p>环境：{source.source.environment}</p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>当前健康</CardTitle>
          <CardDescription>健康是最近探测投影，不代表某个资产中的来源角色。</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col items-start gap-2">
          <DataPlatformStatus status={source.source.health_status} />
          <p className="text-sm text-muted-foreground">
            最近检查：{formatDataPlatformDateTime(source.source.last_checked_at)}
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>凭证状态</CardTitle>
          <CardDescription>系统只返回是否配置，不返回 token 或 vault path。</CardDescription>
        </CardHeader>
        <CardContent>
          <Badge variant={source.source.credential_configured ? "secondary" : "outline"}>
            {source.source.credential_configured ? "已配置" : "未配置"}
          </Badge>
        </CardContent>
      </Card>
    </div>
  );
}

function sourceFormState(source: DataSourceCatalogRead): SourceFormState {
  return {
    config: JSON.stringify(source.source.config, null, 2),
    credentialRef: "",
    enabled: source.source.enabled,
    environment: source.source.environment,
    name: source.source.name,
    quotaPolicy: JSON.stringify(source.source.quota_policy, null, 2),
  };
}

function parseJsonObject(value: string, label: string): Record<string, unknown> {
  const parsed = JSON.parse(value) as unknown;
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error(`${label}必须是 JSON object。`);
  }
  return parsed as Record<string, unknown>;
}
