"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Database } from "lucide-react";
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
import { ConnectionTestDetails } from "@/features/data-platform/data-source-connection-test-details";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  DataSourceCatalogRead,
  SourceConnectorRead,
  SourceConnectionTestRead,
  SourceHealthCheckBatchRead,
} from "@/types/data-platform";

type SourceCreateForm = {
  environment: string;
  healthCheckIntervalMinutes: string;
  name: string;
  sourceKey: string;
  timeoutSeconds: string;
  token: string;
};

type DataSourceCreateDialogProps = {
  connector: SourceConnectorRead | null;
  onOpenChange: (open: boolean) => void;
  open: boolean;
};

type DataSourceConnectorPickerDialogProps = {
  connectors: SourceConnectorRead[];
  onOpenChange: (open: boolean) => void;
  onSelect: (connector: SourceConnectorRead) => void;
  open: boolean;
};

const PUBLIC_AKSHARE_CREDENTIAL_REF = "vault://public/akshare";

export function DataSourceConnectorPickerDialog({
  connectors,
  onOpenChange,
  onSelect,
  open,
}: DataSourceConnectorPickerDialogProps) {
  const configurable = connectors.filter((item) =>
    item.allowed_actions.includes("create_source"),
  );
  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-x-hidden overflow-y-auto overscroll-contain sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>添加外部数据源</DialogTitle>
          <DialogDescription>
            选择本机已安装的来源包。下一步将填写连接参数，并可在保存前测试连接。
          </DialogDescription>
        </DialogHeader>
        <div className="grid gap-2">
          {configurable.map((connector) => (
            <Button
              className="h-auto w-full min-w-0 items-start justify-start whitespace-normal px-4 py-3 text-left"
              key={`${connector.code}:${connector.revision}`}
              onClick={() => onSelect(connector)}
              type="button"
              variant="outline"
            >
              <Database
                aria-hidden="true"
                className="mt-0.5 shrink-0 text-muted-foreground"
              />
              <span className="flex min-w-0 flex-1 flex-col items-start gap-1">
                <span className="flex w-full min-w-0 flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{sourceConnectorName(connector.code)}</span>
                  <span className="shrink-0 text-xs font-normal text-muted-foreground">
                    {connector.version_label}
                  </span>
                </span>
                <span className="break-words text-xs font-normal text-muted-foreground">
                  {connector.api_count} 个原始 API · 标准数据转换器直接调用
                </span>
                <span className="break-words text-xs font-normal text-muted-foreground">
                  {connectorCredentialLabel(connector)}
                </span>
              </span>
            </Button>
          ))}
          {configurable.length === 0 ? (
            <Alert>
              <AlertTitle>当前没有可添加的连接器</AlertTitle>
              <AlertDescription>请确认账号权限或稍后重新加载连接器目录。</AlertDescription>
            </Alert>
          ) : null}
        </div>
        <DialogFooter className="[&>*]:shrink-0">
          <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
            取消
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function DataSourceCreateDialog({
  connector,
  onOpenChange,
  open,
}: DataSourceCreateDialogProps) {
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { client } = useDataPlatformClient();
  const [createdSource, setCreatedSource] = useState<DataSourceCatalogRead | null>(null);
  const [healthResult, setHealthResult] = useState<SourceHealthCheckBatchRead | null>(null);
  const [testResult, setTestResult] = useState<SourceConnectionTestRead | null>(null);
  const [form, setForm] = useState<SourceCreateForm>(() => initialForm(connector));
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (open) {
      setCreatedSource(null);
      setHealthResult(null);
      setTestResult(null);
      setForm(initialForm(connector));
      setFormError(null);
    }
  }, [connector, open]);

  const healthMutation = useMutation({
    mutationFn: async (sourceId: string) => {
      const result = await client!.runSourceHealthCheck(sourceId, {});
      const refreshed = await client!.getSource(sourceId);
      return { refreshed, result };
    },
    onSuccess: ({ refreshed, result }) => {
      setCreatedSource(refreshed);
      setHealthResult(result);
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.sources.all() });
      const passed = result.results.filter((item) => item.status === "healthy").length;
      notify({
        message:
          passed === result.results.length
            ? "外部数据源已保存，连接测试通过。"
            : "外部数据源已保存，但连接测试未全部通过。可修改配置后再次测试。",
        variant: passed === result.results.length ? "success" : "info",
      });
    },
  });

  const testMutation = useMutation({
    mutationFn: () => {
      const draft = sourceDraft(connector, form);
      return client!.testSourceConnection({
        config: draft.config,
        connector_code: draft.connectorCode,
        connector_revision: draft.connectorRevision,
        ...(draft.credentials
          ? { credentials: draft.credentials }
          : { credential_ref: draft.credentialRef }),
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

  const createMutation = useMutation({
    mutationFn: async () => {
      const draft = sourceDraft(connector, form);
      return client!.createSource({
        compliance_policy: {},
        config: draft.config,
        connector_code: draft.connectorCode,
        connector_revision: draft.connectorRevision,
        ...(draft.credentials
          ? { credentials: draft.credentials }
          : { credential_ref: draft.credentialRef }),
        environment: form.environment,
        health_check_interval_seconds:
          parseHealthCheckInterval(form.healthCheckIntervalMinutes) * 60,
        name: requiredText(form.name, "数据源名称"),
        quota_policy: {},
        source_key: validateSourceKey(form.sourceKey),
      });
    },
    onMutate: () => {
      setTestResult(null);
      setHealthResult(null);
    },
    onError: (error) => {
      setFormError(error instanceof Error ? error.message : "数据源配置无效。");
    },
    onSuccess: (created) => {
      setCreatedSource(created);
      setForm((current) => ({ ...current, token: "" }));
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.sources.all() });
      healthMutation.mutate(created.source.id);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    createMutation.mutate();
  }

  const connectorName = sourceConnectorName(connector?.code);

  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-x-hidden overflow-y-auto overscroll-contain sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>配置 {connectorName}</DialogTitle>
          <DialogDescription>
            {createdSource
              ? "连接配置已保存。下方检测结果会成为该数据源最新的健康状态。"
              : "填写一个具体的外部连接。保存后平台会立即检测，并按设定间隔继续检查是否可以读取数据。"}
          </DialogDescription>
        </DialogHeader>

        {!createdSource ? (
          <form onSubmit={submit}>
            <FieldGroup>
              <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
                <Field>
                  <FieldLabel htmlFor="source-create-name">数据源名称</FieldLabel>
                  <Input
                    id="source-create-name"
                    onChange={(event) =>
                      setForm((current) => ({ ...current, name: event.target.value }))
                    }
                    placeholder={`${connectorName} 生产数据源`}
                    value={form.name}
                  />
                  <FieldDescription>用于在列表中识别这项外部连接。</FieldDescription>
                </Field>
                <Field>
                  <FieldLabel htmlFor="source-create-key">数据源标识</FieldLabel>
                  <Input
                    id="source-create-key"
                    onChange={(event) =>
                      setForm((current) => ({ ...current, sourceKey: event.target.value }))
                    }
                    value={form.sourceKey}
                  />
                  <FieldDescription>保存后保持稳定，只能使用小写英文、数字和下划线。</FieldDescription>
                </Field>
              </div>

              <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
                <Field>
                  <FieldLabel htmlFor="source-create-environment">使用环境</FieldLabel>
                  <Select
                    onValueChange={(value) =>
                      setForm((current) => ({ ...current, environment: value }))
                    }
                    value={form.environment}
                  >
                    <SelectTrigger id="source-create-environment">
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
                <Field>
                  <FieldLabel htmlFor="source-create-health-interval">
                    定期检查间隔（分钟）
                  </FieldLabel>
                  <Input
                    id="source-create-health-interval"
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

              {connector?.code === "tushare" ? (
                <Field>
                  <FieldLabel htmlFor="source-create-token">TuShare Token</FieldLabel>
                  <Input
                    autoComplete="new-password"
                    id="source-create-token"
                    onChange={(event) =>
                      setForm((current) => ({
                        ...current,
                        token: event.target.value,
                      }))
                    }
                    placeholder="请输入 TuShare Token"
                    type="password"
                    value={form.token}
                  />
                  <FieldDescription>
                    Token 会由服务端加密保存，并用于创建 TuShare Pro 客户端；保存后页面不会再次显示完整内容。
                  </FieldDescription>
                </Field>
              ) : (
                <Alert>
                  <AlertTitle>AKShare 无需账号凭证</AlertTitle>
                  <AlertDescription>
                    平台向标准数据转换器提供 AKShare 原生模块，不需要填写 Token 或密码。
                  </AlertDescription>
                </Alert>
              )}

              <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
                <Field>
                  <FieldLabel htmlFor="source-create-timeout">连接超时时间（秒）</FieldLabel>
                  <Input
                    id="source-create-timeout"
                    inputMode="decimal"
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
              </div>

              {formError ? (
                <Alert variant="destructive">
                  <AlertTitle>无法保存配置</AlertTitle>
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
              />
              <DialogFooter className="flex-wrap [&>*]:shrink-0">
                <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
                  取消
                </Button>
                <Button
                  disabled={testMutation.isPending || createMutation.isPending}
                  onClick={() => {
                    setFormError(null);
                    testMutation.mutate();
                  }}
                  type="button"
                  variant="outline"
                >
                  {testMutation.isPending ? "正在测试" : "测试连接"}
                </Button>
                <Button disabled={createMutation.isPending} type="submit">
                  {createMutation.isPending ? "正在保存" : "保存并测试"}
                </Button>
              </DialogFooter>
            </FieldGroup>
          </form>
        ) : (
          <div className="flex flex-col gap-4">
            <Alert>
              <AlertTitle>{createdSource.source.name}</AlertTitle>
              <AlertDescription>
                外部数据源已保存。标准数据转换器会按照各数据项的固定来源规则调用原始 API，并将结果转换为标准数据。
              </AlertDescription>
            </Alert>

            <ConnectionTestDetails
              connector={connector}
              healthResult={healthResult}
              pending={healthMutation.isPending}
              requestError={
                healthMutation.isError ? healthMutation.error : null
              }
            />

            <DialogFooter className="flex-wrap [&>*]:shrink-0">
              <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
                完成
              </Button>
              {healthMutation.isError || healthResult ? (
                <Button
                  disabled={healthMutation.isPending}
                  onClick={() => healthMutation.mutate(createdSource.source.id)}
                  type="button"
                >
                  重新测试
                </Button>
              ) : null}
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

export function sourceConnectorName(code: string | undefined) {
  if (code === "akshare") {
    return "AKShare";
  }
  if (code === "tushare") {
    return "TuShare";
  }
  return code ?? "外部数据源";
}

function initialForm(connector: SourceConnectorRead | null): SourceCreateForm {
  const code = connector?.code ?? "source";
  return {
    environment: "production",
    healthCheckIntervalMinutes: "60",
    name: `${sourceConnectorName(code)} 数据源`,
    sourceKey: `${code}_primary`,
    timeoutSeconds: "30",
    token: "",
  };
}

function parseHealthCheckInterval(value: string) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 5 || parsed > 10080) {
    throw new Error("定期检查间隔必须是 5 到 10080 之间的整数分钟数。");
  }
  return parsed;
}

function sourceDraft(connector: SourceConnectorRead | null, form: SourceCreateForm) {
  if (!connector) {
    throw new Error("请先选择连接器。");
  }
  const timeoutSeconds = parsePositiveNumber(form.timeoutSeconds, "连接超时时间");
  const config = { timeout_seconds: timeoutSeconds };
  const token = form.token.trim();
  if (connector.code === "tushare" && !token) {
    throw new Error("请填写 TuShare Token。");
  }
  return {
    config,
    connectorCode: connector.code,
    connectorRevision: connector.revision,
    credentialRef:
      connector.code === "akshare" ? PUBLIC_AKSHARE_CREDENTIAL_REF : undefined,
    credentials: connector.code === "tushare" ? { access_token: token } : undefined,
  };
}

function requiredText(value: string, label: string) {
  const normalized = value.trim();
  if (!normalized) {
    throw new Error(`${label}不能为空。`);
  }
  return normalized;
}

function validateSourceKey(value: string) {
  const normalized = requiredText(value, "数据源标识");
  if (!/^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$/.test(normalized)) {
    throw new Error("数据源标识必须以小写英文字母开头，只能使用小写英文、数字和下划线。");
  }
  return normalized;
}

function parsePositiveNumber(value: string, label: string) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed <= 0 || parsed > 120) {
    throw new Error(`${label}必须在 1 到 120 之间。`);
  }
  return parsed;
}

function connectorCredentialLabel(connector: SourceConnectorRead) {
  return connector.credential_field_names.length === 0
    ? "无需账号凭证"
    : "需要 TuShare Token";
}
