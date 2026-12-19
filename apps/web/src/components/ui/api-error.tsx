"use client";

import { CircleAlert, ChevronDown, LockKeyhole } from "lucide-react";
import { useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { ApiClientError, localizeApiErrorMessage, type ApiErrorDetail } from "@/lib/api/core";

export function ApiErrorAlert({
  error,
  fallbackMessage = "暂时无法完成这项操作，请稍后重试。",
  fallbackTitle = "请求未完成",
  onRetry,
}: {
  error: unknown;
  fallbackMessage?: string;
  fallbackTitle?: string;
  onRetry?: () => void;
}) {
  const apiError = error instanceof ApiClientError ? error : null;
  const detail: ApiErrorDetail | null = apiError
    ? {
        category: apiError.category,
        code: apiError.code,
        diagnostics: apiError.diagnostics,
        message: apiError.serverMessage,
        request_id: apiError.requestId,
        retryable: apiError.retryable,
        suggestion: apiError.suggestion,
        title: apiError.title,
      }
    : null;
  return (
    <Alert variant={apiError?.isPermissionDenied ? "default" : "destructive"}>
      {apiError?.isPermissionDenied ? <LockKeyhole aria-hidden className="size-4" /> : <CircleAlert aria-hidden className="size-4" />}
      <AlertTitle className="leading-5">{detail?.title ?? fallbackTitle}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-2 text-foreground">
        {detail ? (
          <ApiErrorDetailBlock detail={detail} />
        ) : (
          <p className="break-words">{error instanceof Error ? error.message : fallbackMessage}</p>
        )}
        {onRetry && (!apiError || apiError.retryable) && !apiError?.isPermissionDenied ? (
          <Button onClick={onRetry} size="sm" type="button" variant="outline">
            重试
          </Button>
        ) : null}
      </AlertDescription>
    </Alert>
  );
}

export function ApiErrorDetailBlock({
  detail,
  showMessage = true,
}: {
  detail: ApiErrorDetail;
  showMessage?: boolean;
}) {
  const [showDiagnostics, setShowDiagnostics] = useState(false);
  const hasDiagnostics = Object.keys(detail.diagnostics).length > 0;
  return (
    <div className="flex w-full min-w-0 flex-col gap-1">
      {showMessage ? <p className="break-words">{localizeApiErrorMessage(detail.message)}</p> : null}
      <p className="break-words text-sm text-muted-foreground">
        <span className="mr-2 font-medium text-foreground">处理建议</span>
        {detail.suggestion}
      </p>
      <Button aria-expanded={showDiagnostics} onClick={() => setShowDiagnostics((value) => !value)}
        size="sm" type="button" variant="ghost" className="-ml-2 self-start px-2 text-xs text-muted-foreground">
        {showDiagnostics ? "收起技术详情" : "查看技术详情"}
        <ChevronDown aria-hidden className={showDiagnostics ? "rotate-180" : undefined} />
      </Button>
      <div hidden={!showDiagnostics}>
        <div className="grid gap-3 rounded-md bg-muted/60 p-3">
          <dl className="grid min-w-0 gap-3 text-xs sm:grid-cols-2">
            <ErrorFact label="错误类型" value={errorCategoryLabel(detail.category)} />
            <ErrorFact label="处理方式" value={detail.retryable ? "可以重试" : "请按处理建议操作"} />
          </dl>
          <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-2 text-xs">
            <span className="min-w-0">
              <span className="mr-1 font-medium text-foreground">错误代码</span>
              <code className="break-all font-mono">{detail.code}</code>
            </span>
            {detail.request_id ? (
              <span className="min-w-0">
                <span className="mr-1 font-medium text-foreground">请求编号</span>
                <code className="break-all font-mono">{detail.request_id}</code>
              </span>
            ) : null}
          </div>
          {showDiagnostics && hasDiagnostics ? (
            <pre className="max-h-72 min-w-0 overflow-auto text-xs leading-5 text-foreground">
              {JSON.stringify(detail.diagnostics, null, 2)}
            </pre>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function ErrorFact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="break-words text-foreground">{value}</dd>
    </div>
  );
}

function errorCategoryLabel(category: string) {
  const labels: Record<string, string> = {
    authentication: "登录或凭证",
    authorization: "访问权限",
    configuration: "连接配置",
    conflict: "状态冲突",
    data_quality: "数据质量",
    internal: "系统运行",
    network: "网络连接",
    not_found: "内容不存在",
    quota_exhausted: "接口额度",
    rate_limited: "访问频率",
    request: "请求处理",
    schema_drift: "数据结构",
    service: "服务状态",
    timeout: "请求超时",
    upstream: "上游服务",
    validation: "输入校验",
  };
  return labels[category] ?? category;
}
