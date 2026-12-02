"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useEffect, useState } from "react";
import type { RefObject } from "react";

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
import { Textarea } from "@/components/ui/textarea";
import { ConnectionTestDetails } from "@/features/data-platform/data-source-connection-test-details";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import type {
  DataSourceCatalogRead,
  SourceConnectionTestRead,
  SourceConnectorRead,
} from "@/types/data-platform";

type ConfigurationForm = {
  appKey: string;
  environment: string;
  healthCheckIntervalMinutes: string;
  name: string;
  privateKey: string;
  timeoutSeconds: string;
  token: string;
};

type DataSourceConfigurationDialogProps = {
  connector: SourceConnectorRead | null;
  onOpenChange: (open: boolean) => void;
  open: boolean;
  returnFocusRef: RefObject<HTMLButtonElement | null>;
  source: DataSourceCatalogRead | null;
};

export function DataSourceConfigurationDialog({
  connector,
  onOpenChange,
  open,
  returnFocusRef,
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
        ...(draft.credentials ? { credentials: draft.credentials } : {}),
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
        compliance_policy: source?.source.compliance_policy ?? {},
        config: draft.config,
        connector_revision: draft.connectorRevision,
        enabled: source?.source.enabled ?? false,
        environment: form.environment,
        expected_lock_version: source?.source.lock_version ?? null,
        health_check_interval_seconds:
          positiveInteger(form.healthCheckIntervalMinutes, "定期检查间隔", 10080) * 60,
        name: requiredText(form.name, "配置名称"),
        quota_policy: source?.source.quota_policy ?? {},
        ...(draft.credentials ? { credentials: draft.credentials } : {}),
      });
    },
    onError: (error) => {
      setFormError(error instanceof Error ? error.message : "无法保存数据源配置。");
    },
    onSuccess: (configured) => {
      setForm((current) => ({ ...current, appKey: "", privateKey: "", token: "" }));
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.sources.all() });
      notify({
        message: configured.source.enabled ? "配置已保存。" : "配置已保存，数据源仍为禁用。",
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

  const connectorName = connector?.package_name ?? "数据源";
  return (
    <Dialog onOpenChange={(next) => {
      if (!next) setForm(initialForm(connector, source));
      onOpenChange(next);
    }} open={open}>
      <DialogContent
        size="wide"
        onCloseAutoFocus={(event) => {
          if (returnFocusRef.current?.isConnected) {
            event.preventDefault();
            returnFocusRef.current.focus({ preventScroll: true });
          }
        }}
      >
        <DialogHeader>
          <DialogTitle>配置 {connectorName}</DialogTitle>
          <DialogDescription>
            {connector && !connector.credential_field_names.length ? "此来源无需账号凭证。" : null}
            {source ? "保存后保留当前启用状态。" : "新配置保存后处于禁用状态。"}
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
                  aria-describedby="source-config-token-hint"
                  autoComplete="new-password"
                  id="source-config-token"
                  onChange={(event) =>
                    setForm((current) => ({ ...current, token: event.target.value }))
                  }
                  type="password"
                  value={form.token}
                />
                <FieldDescription id="source-config-token-hint">
                  {source ? "留空时沿用已保存的 Token。" : "Token 加密保存。"}
                </FieldDescription>
              </Field>
            ) : null}

            {connector?.code === "futu_openapi" ? <>
              <Field>
                <FieldLabel htmlFor="source-config-app-key">富途 AppKey ID</FieldLabel>
                <Input id="source-config-app-key" autoComplete="new-password" type="password" value={form.appKey}
                  onChange={(event) => setForm((current) => ({ ...current, appKey: event.target.value }))} />
              </Field>
              <Field>
                <FieldLabel htmlFor="source-config-private-key">Ed25519 私钥</FieldLabel>
                <Textarea id="source-config-private-key" aria-describedby="source-config-private-key-hint"
                  rows={4} autoComplete="off" spellCheck={false} value={form.privateKey}
                  onChange={(event) => setForm((current) => ({ ...current, privateKey: event.target.value }))} />
                <FieldDescription id="source-config-private-key-hint">
                  {source ? "两项都留空可沿用已保存的凭证。更新时请同时填写。" : "粘贴完整的 Ed25519 PEM 私钥。凭证加密保存。"}
                </FieldDescription>
              </Field>
            </> : null}

            {hasTimeoutField(connector) || connector?.capability_schema.probe_supported === true ? <div className="grid gap-4 md:grid-cols-2 [&>*]:min-w-0">
              {hasTimeoutField(connector) ? <Field>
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
              </Field> : null}
              {connector?.capability_schema.probe_supported === true ? <Field>
                <FieldLabel htmlFor="source-config-health-interval">定期检查间隔（分钟）</FieldLabel>
                <Input
                  aria-describedby="source-config-interval-hint"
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
                <FieldDescription id="source-config-interval-hint">
                  {connector?.capability_schema.probe_supported === true
                    ? "启用后生效，范围为 5 分钟至 7 天。"
                    : "在线检查接通后生效，范围为 5 分钟至 7 天。"}
                </FieldDescription>
              </Field> : null}
            </div> : null}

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
              <Button onClick={() => { setForm(initialForm(connector, source)); onOpenChange(false); }} type="button" variant="outline">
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

function hasTimeoutField(connector: SourceConnectorRead | null) {
  const properties = connector?.config_schema.properties;
  return Boolean(properties && typeof properties === "object" && Object.hasOwn(properties, "timeout_seconds"));
}

function initialForm(
  connector: SourceConnectorRead | null,
  source: DataSourceCatalogRead | null,
): ConfigurationForm {
  return {
    appKey: "",
    environment: source?.source.environment ?? "production",
    healthCheckIntervalMinutes: String(
      Math.round((source?.source.health_check_interval_seconds ?? 3600) / 60),
    ),
    name: source?.source.name ?? `${connector?.package_name ?? "数据源"} 配置`,
    privateKey: "",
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
  const appKey = form.appKey.trim();
  const privateKey = form.privateKey.trim();
  if (connector.code === "tushare" && !token && !source) {
    throw new Error("首次配置 TuShare 时必须填写 Token。");
  }
  if (connector.code === "futu_openapi" && (!source || appKey || privateKey) && !(appKey && privateKey)) {
    throw new Error("请同时填写富途 AppKey ID 和 Ed25519 私钥。");
  }
  const credentials: Record<string, string> | undefined = connector.code === "futu_openapi" && appKey && privateKey
    ? { app_key: appKey, private_key: privateKey }
    : connector.code === "tushare" && token ? { access_token: token } : undefined;
  return {
    config: hasTimeoutField(connector) ? { timeout_seconds: positiveNumber(form.timeoutSeconds, "连接超时时间", 120) } : {},
    connectorCode: connector.code,
    connectorRevision: connector.revision,
    credentials,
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
  if (!Number.isFinite(parsed) || parsed < 1 || parsed > maximum) {
    throw new Error(`${label}必须在 1 到 ${maximum} 之间。`);
  }
  return parsed;
}

function numberConfig(value: unknown, fallback: number) {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}
