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
import { ConnectionTestDetails } from "@/features/data-platform/data-source-connection-test-details";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  DataSourceCatalogRead,
  SourceConnectionTestRead,
  SourceConnectorRead,
} from "@/types/data-platform";

type ConfigurationForm = {
  environment: string;
  healthCheckIntervalMinutes: string;
  name: string;
  timeoutSeconds: string;
  token: string;
};

type DataSourceConfigurationDialogProps = {
  connector: SourceConnectorRead | null;
  onOpenChange: (open: boolean) => void;
  open: boolean;
  source: DataSourceCatalogRead | null;
};

const PUBLIC_AKSHARE_CREDENTIAL_REF = "vault://public/akshare";

export function DataSourceConfigurationDialog({
  connector,
  onOpenChange,
  open,
  source,
}: DataSourceConfigurationDialogProps) {
  const queryClient = useQueryClient();
  const { notify } = useNotifications();
  const { client } = useDataPlatformClient();
  const [form, setForm] = useState<ConfigurationForm>(() => initialForm(connector, source));
  const [formError, setFormError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<SourceConnectionTestRead | null>(null);

  useEffect(() => {
    if (!open) return;
    setForm(initialForm(connector, source));
    setFormError(null);
    setTestResult(null);
  }, [connector, open, source]);

  const testMutation = useMutation({
    mutationFn: () => {
      const draft = configurationDraft(connector, source, form);
      return client!.testSourceConnection({
        config: draft.config,
        connector_code: draft.connectorCode,
        connector_revision: draft.connectorRevision,
        ...(draft.credentials
          ? { credentials: draft.credentials }
          : draft.credentialRef
            ? { credential_ref: draft.credentialRef }
            : {}),
        ...(source ? { source_id: source.source.id } : {}),
      });
    },
    onError: () => setTestResult(null),
    onSuccess: (result) => {
      setFormError(null);
      setTestResult(result);
    },
  });

  const saveMutation = useMutation({
    mutationFn: () => {
      const draft = configurationDraft(connector, source, form);
      return client!.configureSource(draft.connectorCode, {
        compliance_policy: {},
        config: draft.config,
        connector_revision: draft.connectorRevision,
        enabled: source?.source.enabled ?? false,
        environment: form.environment,
        expected_lock_version: source?.source.lock_version ?? null,
        health_check_interval_seconds:
          positiveInteger(form.healthCheckIntervalMinutes, "定期检查间隔", 10080) * 60,
        name: requiredText(form.name, "配置名称"),
        quota_policy: {},
        ...(draft.credentials
          ? { credentials: draft.credentials }
          : draft.credentialRef
            ? { credential_ref: draft.credentialRef }
            : {}),
      });
    },
    onError: (error) => {
      setFormError(error instanceof Error ? error.message : "无法保存数据源配置。");
    },
    onSuccess: (configured) => {
      setForm((current) => ({ ...current, token: "" }));
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.sources.all() });
      notify({
        message: configured.source.enabled
          ? "来源配置已保存，授权状态保持启用；实际执行以已接通能力为准。"
          : "来源配置已保存并保持禁用，可在确认配置后显式启用授权。",
        variant: "success",
      });
      onOpenChange(false);
    },
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError(null);
    saveMutation.mutate();
  }

  const connectorName = sourceConnectorName(connector?.code);
  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>配置 {connectorName}</DialogTitle>
          <DialogDescription>
            配置平台凭证引用、授权环境和健康检查周期。保存不会联网或自动启用；在线测试按已接入能力开放。
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit}>
          <FieldGroup>
            <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
              <Field>
                <FieldLabel htmlFor="source-config-name">配置名称</FieldLabel>
                <Input
                  id="source-config-name"
                  autoComplete="off"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, name: event.target.value }))
                  }
                  value={form.name}
                />
                <FieldDescription>用于说明这类连接器当前采用的配置。</FieldDescription>
              </Field>
              <Field>
                <FieldLabel htmlFor="source-config-environment">使用环境</FieldLabel>
                <Select
                  onValueChange={(value) =>
                    setForm((current) => ({ ...current, environment: value }))
                  }
                  value={form.environment}
                >
                  <SelectTrigger id="source-config-environment"><SelectValue /></SelectTrigger>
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

            {connector?.code === "tushare" ? (
              <Field>
                <FieldLabel htmlFor="source-config-token">TuShare Token</FieldLabel>
                <Input
                  autoComplete="new-password"
                  id="source-config-token"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, token: event.target.value }))
                  }
                  placeholder={source ? "留空表示继续使用已保存的 Token" : "请输入 TuShare Token"}
                  type="password"
                  value={form.token}
                />
                <FieldDescription>
                  Token 由服务端加密保存；页面不会显示已经保存的完整内容。
                </FieldDescription>
              </Field>
            ) : (
              <Alert>
                <AlertTitle>AKShare 无需账号凭证</AlertTitle>
                <AlertDescription>
                  WealthQuant 的 AKShare adapter 无需账号凭证，平台只保存连接策略。
                </AlertDescription>
              </Alert>
            )}

            <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
              <Field>
                <FieldLabel htmlFor="source-config-timeout">连接超时时间（秒）</FieldLabel>
                <Input
                  id="source-config-timeout"
                  max={120}
                  min={1}
                  onChange={(event) =>
                    setForm((current) => ({ ...current, timeoutSeconds: event.target.value }))
                  }
                  type="number"
                  value={form.timeoutSeconds}
                />
              </Field>
              <Field>
                <FieldLabel htmlFor="source-config-health-interval">定期检查间隔（分钟）</FieldLabel>
                <Input
                  id="source-config-health-interval"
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
                <FieldDescription>接通检查能力且启用后生效，最短 5 分钟，最长 7 天。</FieldDescription>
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
              requestError={testMutation.isError ? testMutation.error : null}
              result={testResult}
            />
            <DialogFooter className="flex-wrap [&>*]:shrink-0">
              <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
                取消
              </Button>
              {connector?.capability_schema.probe_supported === true ? <Button
                disabled={testMutation.isPending || saveMutation.isPending}
                onClick={() => {
                  setFormError(null);
                  testMutation.mutate();
                }}
                type="button"
                variant="outline"
              >
                {testMutation.isPending ? "正在测试" : "测试配置"}
              </Button> : null}
              <Button disabled={saveMutation.isPending} type="submit">
                {saveMutation.isPending ? "正在保存" : "保存配置"}
              </Button>
            </DialogFooter>
          </FieldGroup>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function sourceConnectorName(code: string | undefined) {
  if (code === "akshare") return "AKShare";
  if (code === "tushare") return "TuShare";
  return code ?? "外部数据源";
}

function initialForm(
  connector: SourceConnectorRead | null,
  source: DataSourceCatalogRead | null,
): ConfigurationForm {
  return {
    environment: source?.source.environment ?? "production",
    healthCheckIntervalMinutes: String(
      Math.round((source?.source.health_check_interval_seconds ?? 3600) / 60),
    ),
    name: source?.source.name ?? `${sourceConnectorName(connector?.code)} 配置`,
    timeoutSeconds: String(numberConfig(source?.source.config.timeout_seconds, 30)),
    token: "",
  };
}

function configurationDraft(
  connector: SourceConnectorRead | null,
  source: DataSourceCatalogRead | null,
  form: ConfigurationForm,
) {
  if (!connector) throw new Error("请先选择连接器。");
  const token = form.token.trim();
  if (connector.code === "tushare" && !token && !source) {
    throw new Error("首次配置 TuShare 时必须填写 Token。");
  }
  return {
    config: { timeout_seconds: positiveNumber(form.timeoutSeconds, "连接超时时间", 120) },
    connectorCode: connector.code,
    connectorRevision: connector.revision,
    credentialRef:
      connector.code === "akshare" && !source ? PUBLIC_AKSHARE_CREDENTIAL_REF : undefined,
    credentials: connector.code === "tushare" && token ? { access_token: token } : undefined,
  };
}

function requiredText(value: string, label: string) {
  const normalized = value.trim();
  if (!normalized) throw new Error(`${label}不能为空。`);
  return normalized;
}

function positiveInteger(value: string, label: string, maximum: number) {
  const parsed = Number(value);
  if (!Number.isInteger(parsed) || parsed < 5 || parsed > maximum) {
    throw new Error(`${label}必须是 5 到 ${maximum} 之间的整数分钟数。`);
  }
  return parsed;
}

function positiveNumber(value: string, label: string, maximum: number) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed) || parsed <= 0 || parsed > maximum) {
    throw new Error(`${label}必须在 1 到 ${maximum} 之间。`);
  }
  return parsed;
}

function numberConfig(value: unknown, fallback: number) {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}
