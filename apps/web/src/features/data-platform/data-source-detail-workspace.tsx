"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
  dataPlatformEnvironmentLabel,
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
  environment: string;
  healthCheckIntervalMinutes: string;
  name: string;
  quotaPolicy: string;
  token: string;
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
      notify({ message: "外部数据源配置已保存。请执行健康检查确认连接状态。", variant: "success" });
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
    return <LoginRequiredState>登录后才能查看外部数据源详情。</LoginRequiredState>;
  }

  function submitUpdate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form || !sourceQuery.data) {
      return;
    }
    try {
      const payload: DataSourceUpdate = {
        config: parseJsonObject(form.config, "非敏感配置"),
        environment: form.environment,
        expected_lock_version: sourceQuery.data.source.lock_version,
        health_check_interval_seconds:
          parseIntervalMinutes(form.healthCheckIntervalMinutes) * 60,
        name: form.name.trim(),
        quota_policy: parseJsonObject(form.quotaPolicy, "额度政策"),
      };
      if (form.token.trim()) {
        payload.credentials = { access_token: form.token.trim() };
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
          <Link href="/data/sources">返回外部数据源</Link>
        </Button>
      }
      description="这里查看外部系统提供哪些接口、连接是否健康，以及哪些标准数据会按规则读取这些接口。接口响应只在转换时短暂使用，不会单独保存。"
      title={sourceQuery.data?.source.name ?? sourceId}
    >
      {sourceQuery.isPending ? <LoadingState>正在加载外部数据源详情…</LoadingState> : null}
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
              <CardTitle>外部接口与标准数据</CardTitle>
              <CardDescription>
                “外部数据接口”表示可以临时读取什么；“生成的标准数据”是平台转换、校验后真正保存和使用的结果。
              </CardDescription>
            </CardHeader>
            <CardContent>
              {streamsQuery.isPending ? <LoadingState>正在加载外部数据接口…</LoadingState> : null}
              {streamsQuery.isError ? (
                <DataPlatformErrorState
                  error={streamsQuery.error}
                  onRetry={() => void streamsQuery.refetch()}
                />
              ) : null}
              {streamsQuery.data?.length === 0 ? (
                <DataPlatformEmptyState title="尚无外部数据接口">
                  当前外部数据源尚未绑定可读取的数据接口。
                </DataPlatformEmptyState>
              ) : null}
              {streamsQuery.data && streamsQuery.data.length > 0 ? (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>外部数据接口</TableHead>
                      <TableHead>健康</TableHead>
                      <TableHead>限额覆盖</TableHead>
                      <TableHead>生成的标准数据</TableHead>
                      <TableHead>最近字段结构检查</TableHead>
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
                              <Badge variant="secondary">暂未生成标准数据</Badge>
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
                              <SelectItem value="development">开发环境</SelectItem>
                              <SelectItem value="test">测试环境</SelectItem>
                              <SelectItem value="staging">预发布环境</SelectItem>
                              <SelectItem value="production">生产环境</SelectItem>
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
                      <FieldLabel htmlFor="source-quota">访问限额规则 JSON</FieldLabel>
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
                    {sourceQuery.data.source.connector_code === "akshare" ? null : (
                      <Field>
                        <FieldLabel htmlFor="source-token">新的 TuShare Token</FieldLabel>
                        <Input
                          autoComplete="new-password"
                          disabled={!sourceQuery.data.allowed_actions.includes("update_credentials")}
                          id="source-token"
                          onChange={(event) =>
                            setForm((current) =>
                              current ? { ...current, token: event.target.value } : current,
                            )
                          }
                          placeholder={
                            sourceQuery.data.source.credential_configured
                              ? "已配置；留空保持不变"
                              : "请输入 TuShare Token"
                          }
                          type="password"
                          value={form.token}
                        />
                      </Field>
                    )}
                    <Field>
                      <FieldLabel htmlFor="source-health-interval">
                        定期健康检查间隔（分钟）
                      </FieldLabel>
                      <Input
                        disabled={!sourceQuery.data.allowed_actions.includes("update")}
                        id="source-health-interval"
                        max={10080}
                        min={5}
                        onChange={(event) =>
                          setForm((current) =>
                            current
                              ? {
                                  ...current,
                                  healthCheckIntervalMinutes: event.target.value,
                                }
                              : current,
                          )
                        }
                        type="number"
                        value={form.healthCheckIntervalMinutes}
                      />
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
  const requiresCredential = source.source.connector_code !== "akshare";

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card>
        <CardHeader>
          <CardTitle>外部连接信息</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-2 text-sm">
          <p>来源标识：{source.source.source_key}</p>
          <p>
            连接器：{source.source.connector_code} r{source.source.connector_revision}
          </p>
          <p>环境：{dataPlatformEnvironmentLabel(source.source.environment)}</p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>当前健康</CardTitle>
          <CardDescription>健康状态来自最近一次连接检查，不代表它一定是某项数据的主来源。</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col items-start gap-2">
          <DataPlatformStatus status={source.source.health_status} />
          <p className="text-sm text-muted-foreground">
            最近检查：{formatDataPlatformDateTime(source.source.last_checked_at)}
          </p>
          <p className="text-sm text-muted-foreground">
            定期检查：每 {Math.round(source.source.health_check_interval_seconds / 60)} 分钟
          </p>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>{requiresCredential ? "凭证状态" : "凭证要求"}</CardTitle>
          <CardDescription>
            {requiresCredential
              ? "系统只显示 Token 是否已配置，不会展示完整 Token。"
              : "AKShare 使用公开接口，不需要账号凭证。"}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Badge
            variant={
              !requiresCredential || source.source.credential_configured ? "secondary" : "outline"
            }
          >
            {requiresCredential
              ? source.source.credential_configured
                ? "已配置"
                : "未配置"
              : "无需凭证"}
          </Badge>
        </CardContent>
      </Card>
    </div>
  );
}

function sourceFormState(source: DataSourceCatalogRead): SourceFormState {
  return {
    config: JSON.stringify(source.source.config, null, 2),
    environment: source.source.environment,
    healthCheckIntervalMinutes: String(
      Math.round(source.source.health_check_interval_seconds / 60),
    ),
    name: source.source.name,
    quotaPolicy: JSON.stringify(source.source.quota_policy, null, 2),
    token: "",
  };
}

function parseIntervalMinutes(value: string) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 5 || parsed > 10080) {
    throw new Error("定期健康检查间隔必须是 5 到 10080 之间的整数分钟数。");
  }
  return parsed;
}

function parseJsonObject(value: string, label: string): Record<string, unknown> {
  const parsed = JSON.parse(value) as unknown;
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error(`${label}必须是 JSON 对象。`);
  }
  return parsed as Record<string, unknown>;
}
