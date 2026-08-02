"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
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
import { Separator } from "@/components/ui/separator";
import {
  dataPlatformEnvironmentLabel,
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
} from "@/features/data-platform/data-platform-presenters";
import { ConnectionTestDetails } from "@/features/data-platform/data-source-connection-test-details";
import { sourceConnectorName } from "@/features/data-platform/data-source-create-dialog";
import { SourceApiCatalogDialog } from "@/features/data-platform/source-api-catalog-dialog";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  DataSourceCatalogRead,
  SourceConnectionTestRead,
  SourceHealthCheckBatchRead,
  SourceConnectorRead,
} from "@/types/data-platform";

export type DataSourceDialogMode = "configure" | "details";

type DataSourceManageDialogProps = {
  connector: SourceConnectorRead | null;
  mode: DataSourceDialogMode | null;
  onOpenChange: (open: boolean) => void;
  source: DataSourceCatalogRead | null;
};

type SourceEditForm = {
  environment: string;
  healthCheckIntervalMinutes: string;
  name: string;
  timeoutSeconds: string;
  token: string;
};

export function DataSourceManageDialog({
  connector,
  mode,
  onOpenChange,
  source,
}: DataSourceManageDialogProps) {
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { client } = useDataPlatformClient();
  const [currentSource, setCurrentSource] = useState<DataSourceCatalogRead | null>(source);
  const [form, setForm] = useState<SourceEditForm>(() => sourceEditForm(source));
  const [formError, setFormError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<SourceConnectionTestRead | null>(null);
  const [savedHealthResult, setSavedHealthResult] =
    useState<SourceHealthCheckBatchRead | null>(null);
  const open = Boolean(mode && source);
  const managedSource = currentSource ?? source;
  const canUpdateCredentials =
    managedSource?.allowed_actions.includes("update_credentials") ?? false;

  useEffect(() => {
    if (open) {
      setCurrentSource(source);
      setForm(sourceEditForm(source));
      setFormError(null);
      setTestResult(null);
      setSavedHealthResult(null);
    }
  }, [open, source]);

  const testMutation = useMutation({
    mutationFn: () => {
      const draft = editDraft(managedSource, form);
      return client!.testSourceConnection({
        config: draft.config,
        connector_code: managedSource!.source.connector_code,
        connector_revision: managedSource!.source.connector_revision,
        ...(draft.credentials ? { credentials: draft.credentials } : {}),
        source_id: managedSource!.source.id,
      });
    },
    onError: () => {
      setTestResult(null);
      setFormError(null);
    },
    onSuccess: (result) => {
      setFormError(null);
      setTestResult(result);
    },
  });

  const saveMutation = useMutation({
    mutationFn: async ({ testAfterSave }: { testAfterSave: boolean }) => {
      const draft = editDraft(managedSource, form);
      const updated = await client!.updateSource(managedSource!.source.id, {
        config: draft.config,
        environment: form.environment,
        expected_lock_version: managedSource!.source.lock_version,
        health_check_interval_seconds:
          positiveInteger(form.healthCheckIntervalMinutes, "定期检查间隔", 10080) * 60,
        name: requiredText(form.name, "数据源名称"),
        ...(draft.credentials ? { credentials: draft.credentials } : {}),
      });
      if (!testAfterSave) {
        return { health: null, updated };
      }
      const health = await client!.runSourceHealthCheck(managedSource!.source.id, {});
      const refreshed = await client!.getSource(managedSource!.source.id);
      return { health, updated: refreshed };
    },
    onMutate: ({ testAfterSave }) => {
      if (testAfterSave) {
        setTestResult(null);
        setSavedHealthResult(null);
      }
    },
    onError: (error) => {
      setFormError(error instanceof Error ? error.message : "无法保存数据源配置。");
    },
    onSuccess: ({ health, updated }) => {
      setCurrentSource(updated);
      setForm((current) => ({ ...current, token: "" }));
      queryClient.setQueryData(
        dataPlatformQueryKeys.sources.detail(updated.source.id),
        updated,
      );
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.sources.all() });
      if (health) {
        setSavedHealthResult(health);
        notify({ message: "配置已保存，并完成连接测试。", variant: "success" });
      } else {
        notify({ message: "外部数据源配置已保存。", variant: "success" });
        onOpenChange(false);
      }
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    saveMutation.mutate({ testAfterSave: true });
  }

  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-x-hidden overflow-y-auto overscroll-contain sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>
            {mode === "configure" ? "配置外部数据源" : "外部数据源详情"}
          </DialogTitle>
          <DialogDescription>
            {mode === "configure"
              ? "修改连接参数、Token 和定期健康检查间隔。标准数据是否使用这项连接，由各自的来源规则决定。页面不会显示已保存的敏感凭证。"
              : "查看这项外部连接的用途、状态和可获取的来源原始数据。"}
          </DialogDescription>
        </DialogHeader>
        {managedSource && mode === "details" ? (
          <SourceDetails
            connector={connector}
            onClose={() => onOpenChange(false)}
            source={managedSource}
          />
        ) : null}
        {managedSource && mode === "configure" ? (
          <form onSubmit={submit}>
            <FieldGroup>
              <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
                <Field>
                  <FieldLabel htmlFor="source-edit-name">数据源名称</FieldLabel>
                  <Input
                    id="source-edit-name"
                    onChange={(event) =>
                      setForm((current) => ({ ...current, name: event.target.value }))
                    }
                    value={form.name}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="source-edit-environment">使用环境</FieldLabel>
                  <Select
                    onValueChange={(value) =>
                      setForm((current) => ({ ...current, environment: value }))
                    }
                    value={form.environment}
                  >
                    <SelectTrigger id="source-edit-environment">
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
              {managedSource.source.connector_code === "tushare" ? (
                <Field>
                  <FieldLabel htmlFor="source-edit-token">新的 TuShare Token</FieldLabel>
                  <Input
                    autoComplete="new-password"
                    disabled={!canUpdateCredentials}
                    id="source-edit-token"
                    onChange={(event) =>
                      setForm((current) => ({
                        ...current,
                        token: event.target.value,
                      }))
                    }
                    placeholder="留空表示继续使用已保存的 Token"
                    type="password"
                    value={form.token}
                  />
                  <FieldDescription>
                    {canUpdateCredentials
                      ? "填写后会替换原 Token，并由服务端加密保存。"
                      : "当前账号不能更换 Token；测试连接时会继续使用已保存的 Token。"}
                  </FieldDescription>
                </Field>
              ) : (
                <Alert>
                  <AlertTitle>AKShare 无需账号凭证</AlertTitle>
                  <AlertDescription>这里只需配置连接超时时间。</AlertDescription>
                </Alert>
              )}
              <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
                <Field>
                  <FieldLabel htmlFor="source-edit-timeout">连接超时时间（秒）</FieldLabel>
                  <Input
                    id="source-edit-timeout"
                    max={120}
                    min={1}
                    onChange={(event) =>
                      setForm((current) => ({
                        ...current,
                        timeoutSeconds: event.target.value,
                      }))
                    }
                    type="number"
                    value={form.timeoutSeconds}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="source-edit-health-interval">
                    定期检查间隔（分钟）
                  </FieldLabel>
                  <Input
                    id="source-edit-health-interval"
                    max={10080}
                    min={5}
                    onChange={(event) =>
                      setForm((current) => ({
                        ...current,
                        healthCheckIntervalMinutes: event.target.value,
                      }))
                    }
                    type="number"
                    value={form.healthCheckIntervalMinutes}
                  />
                  <FieldDescription>最短 5 分钟，最长 7 天。</FieldDescription>
                </Field>
              </div>
              {formError ? (
                <Alert variant="destructive">
                  <AlertTitle>无法完成操作</AlertTitle>
                  <AlertDescription>{formError}</AlertDescription>
                </Alert>
              ) : null}
              <ConnectionTestDetails
                connector={connector}
                pending={testMutation.isPending}
                requestError={
                  testMutation.isError ? testMutation.error : null
                }
                result={testResult}
                healthResult={savedHealthResult}
              />
              <DialogFooter className="flex-wrap [&>*]:shrink-0">
                <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
                  取消
                </Button>
                <Button
                  disabled={testMutation.isPending || saveMutation.isPending}
                  onClick={() => {
                    setFormError(null);
                    testMutation.mutate();
                  }}
                  type="button"
                  variant="outline"
                >
                  {testMutation.isPending ? "正在测试" : "测试连接"}
                </Button>
                <Button
                  disabled={saveMutation.isPending}
                  onClick={() => saveMutation.mutate({ testAfterSave: false })}
                  type="button"
                  variant="outline"
                >
                  保存配置
                </Button>
                <Button disabled={saveMutation.isPending} type="submit">
                  {saveMutation.isPending ? "正在保存" : "保存并测试"}
                </Button>
              </DialogFooter>
            </FieldGroup>
          </form>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

export function DataSourceDeleteDialog({
  onOpenChange,
  open,
  source,
}: {
  onOpenChange: (open: boolean) => void;
  open: boolean;
  source: DataSourceCatalogRead | null;
}) {
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { client } = useDataPlatformClient();
  const deleteMutation = useMutation({
    mutationFn: () =>
      client!.deleteSource(source!.source.id, source!.source.lock_version),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.sources.all() });
      notify({ message: "外部数据源已删除。现有标准数据缓存不会随连接一并删除。", variant: "success" });
      onOpenChange(false);
    },
  });

  return (
    <Dialog onOpenChange={onOpenChange} open={open && Boolean(source)}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>删除外部数据源</DialogTitle>
          <DialogDescription>
            删除后，标准数据不能再通过这项连接获取更新。现有标准数据缓存不会随连接一并删除，但缓存过期后需要有符合固定来源规则的其他连接才能更新。
          </DialogDescription>
        </DialogHeader>
        {source ? (
          <Alert variant="destructive">
            <AlertTitle>{source.source.name}</AlertTitle>
            <AlertDescription>
              数据源标识 {source.source.source_key} 将被保留，不能重复使用。
            </AlertDescription>
          </Alert>
        ) : null}
        {deleteMutation.isError ? (
          <DataPlatformErrorState error={deleteMutation.error} />
        ) : null}
        <DialogFooter>
          <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
            取消
          </Button>
          <Button
            disabled={deleteMutation.isPending}
            onClick={() => deleteMutation.mutate()}
            type="button"
            variant="destructive"
          >
            {deleteMutation.isPending ? "正在删除" : "确认删除"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function SourceDetails({
  connector,
  onClose,
  source,
}: {
  connector: SourceConnectorRead | null;
  onClose: () => void;
  source: DataSourceCatalogRead;
}) {
  const configItems = sourceConfigItems(source);
  const [apiCatalogOpen, setApiCatalogOpen] = useState(false);
  return (
    <div className="flex flex-col gap-5">
      <div className="grid gap-3 text-sm md:grid-cols-2 [&>*]:min-w-0">
        <DetailItem label="数据源名称" value={source.source.name} />
        <DetailItem
          label="连接器"
          value={
            connector?.version_label ?? sourceConnectorName(source.source.connector_code)
          }
        />
        <DetailItem label="调用方式" value="原生 Python 包" />
        <DetailItem label="数据源标识" value={source.source.source_key} mono />
        <DetailItem
          label="使用环境"
          value={dataPlatformEnvironmentLabel(source.source.environment)}
        />
        <div className="flex flex-col gap-1">
          <span className="text-muted-foreground">健康状态</span>
          <DataPlatformStatus status={source.source.health_status} />
        </div>
        <DetailItem
          label="凭证要求"
          value={
            source.source.connector_code === "akshare"
              ? "无需凭证"
              : source.source.credential_configured
                ? "已配置 Token"
                : "未配置 Token"
          }
        />
        <DetailItem
          label="最近检查时间"
          value={formatDataPlatformDateTime(source.source.last_checked_at)}
        />
        <DetailItem
          label="定期健康检查"
          value={healthCheckIntervalLabel(source.source.health_check_interval_seconds)}
        />
      </div>
      <Separator />
      <div className="flex flex-col gap-3">
        <h3 className="text-sm font-medium">连接参数</h3>
        <div className="grid gap-3 text-sm md:grid-cols-2 [&>*]:min-w-0">
          {configItems.map((item) => (
            <DetailItem key={item.label} label={item.label} value={item.value} />
          ))}
        </div>
      </div>
      <Separator />
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex min-w-0 flex-col gap-1">
            <h3 className="text-sm font-medium">本地支持的原始 API</h3>
            <p className="max-w-2xl text-xs leading-5 text-muted-foreground">
              当前安装的 {connector?.version_label ?? "来源包"} 共提供 {connector?.api_count ?? 0}{" "}
              个原始 API。平台只管理连接与能力目录，不改写原始返回值；标准数据转换器按照各数据项的固定规则调用所需接口。
            </p>
          </div>
          <Button
            disabled={!connector || connector.api_count === 0}
            onClick={() => setApiCatalogOpen(true)}
            size="sm"
            type="button"
            variant="outline"
          >
            查看原始 API 目录
          </Button>
        </div>
      </div>
      {connector ? (
        <SourceApiCatalogDialog
          connector={connector}
          onOpenChange={setApiCatalogOpen}
          open={apiCatalogOpen}
        />
      ) : null}
      <DialogFooter>
        <Button onClick={onClose} type="button" variant="outline">
          关闭
        </Button>
      </DialogFooter>
    </div>
  );
}

function DetailItem({
  label,
  mono = false,
  value,
}: {
  label: string;
  mono?: boolean;
  value: string;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="text-muted-foreground">{label}</span>
      <span className={mono ? "break-all font-mono text-xs" : "break-words"}>{value}</span>
    </div>
  );
}

function sourceEditForm(source: DataSourceCatalogRead | null): SourceEditForm {
  const config = source?.source.config ?? {};
  return {
    environment: source?.source.environment ?? "production",
    healthCheckIntervalMinutes: String(
      Math.round((source?.source.health_check_interval_seconds ?? 3600) / 60),
    ),
    name: source?.source.name ?? "",
    timeoutSeconds: String(numberConfig(config.timeout_seconds, 30)),
    token: "",
  };
}

function healthCheckIntervalLabel(seconds: number) {
  if (seconds % 86400 === 0) {
    return `每 ${seconds / 86400} 天`;
  }
  if (seconds % 3600 === 0) {
    return `每 ${seconds / 3600} 小时`;
  }
  return `每 ${Math.round(seconds / 60)} 分钟`;
}

function editDraft(source: DataSourceCatalogRead | null, form: SourceEditForm) {
  if (!source) {
    throw new Error("请先选择数据源。");
  }
  const timeoutSeconds = positiveNumber(form.timeoutSeconds, "连接超时时间", 120);
  const config = {
    timeout_seconds: timeoutSeconds,
  };
  const token = form.token.trim();
  return {
    config,
    credentials: token ? { access_token: token } : undefined,
  };
}

function sourceConfigItems(source: DataSourceCatalogRead) {
  const config = source.source.config;
  const items = [
    {
      label: "连接超时时间",
      value: `${numberConfig(config.timeout_seconds, 30)} 秒`,
    },
  ];
  return items;
}

function numberConfig(value: unknown, fallback: number) {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

function requiredText(value: string, label: string) {
  const normalized = value.trim();
  if (!normalized) {
    throw new Error(`${label}不能为空。`);
  }
  return normalized;
}

function positiveNumber(value: string, label: string, maximum: number) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed <= 0 || parsed > maximum) {
    throw new Error(`${label}必须在 1 到 ${maximum} 之间。`);
  }
  return parsed;
}

function positiveInteger(value: string, label: string, maximum: number) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 1 || parsed > maximum) {
    throw new Error(`${label}必须是 1 到 ${maximum} 之间的整数。`);
  }
  return parsed;
}
