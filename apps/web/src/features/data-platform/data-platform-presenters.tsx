import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { DataPlatformApiError } from "@/lib/api/data-platform";

const statusLabels: Record<string, string> = {
  active: "已启用",
  allowed: "适用",
  blocked: "阻断",
  cancelled: "已取消",
  committed: "已提交",
  degraded: "降级",
  disabled: "已停用",
  failed: "失败",
  healthy: "健康",
  inactive: "未启用",
  passed: "通过",
  pending: "等待中",
  queued: "排队中",
  ready: "就绪",
  review: "需复核",
  running: "运行中",
  succeeded: "成功",
  unhealthy: "异常",
  unknown: "未知",
};

export function dataPlatformStatusLabel(status: string | null | undefined) {
  return status ? (statusLabels[status.toLowerCase()] ?? status) : "暂无";
}

export function dataPlatformStatusTone(status: string | null | undefined): StatusTone {
  const normalized = status?.toLowerCase();
  if (["active", "allowed", "committed", "healthy", "passed", "ready", "succeeded"].includes(normalized ?? "")) {
    return "ok";
  }
  if (["blocked", "failed", "unhealthy"].includes(normalized ?? "")) {
    return "failed";
  }
  if (["degraded", "pending", "queued", "review", "running"].includes(normalized ?? "")) {
    return "degraded";
  }
  return "neutral";
}

export function DataPlatformStatus({ status }: { status: string | null | undefined }) {
  return (
    <StatusPill tone={dataPlatformStatusTone(status)}>
      {dataPlatformStatusLabel(status)}
    </StatusPill>
  );
}

export function DataPlatformErrorState({
  error,
  onRetry,
}: {
  error: unknown;
  onRetry?: () => void;
}) {
  const apiError = error instanceof DataPlatformApiError ? error : null;
  return (
    <Alert variant={apiError?.isPermissionDenied ? "default" : "destructive"}>
      <AlertTitle>{apiError?.isPermissionDenied ? "权限不足" : "数据加载失败"}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-3">
        <p>
          {error instanceof Error
            ? error.message
            : "无法读取目标数据平台，请稍后重试。"}
        </p>
        {onRetry && !apiError?.isPermissionDenied ? (
          <Button onClick={onRetry} size="sm" type="button" variant="outline">
            重新加载
          </Button>
        ) : null}
      </AlertDescription>
    </Alert>
  );
}

export function DataPlatformEmptyState({
  action,
  children,
  title,
}: {
  action?: ReactNode;
  children: ReactNode;
  title: string;
}) {
  return (
    <EmptyState action={action} title={title}>
      {children}
    </EmptyState>
  );
}

export function JsonEvidence({ value }: { value: unknown }) {
  return (
    <pre className="max-h-72 overflow-auto rounded-md bg-muted p-3 text-xs leading-5">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function formatDataPlatformDateTime(value: string | null | undefined) {
  if (!value) {
    return "暂无";
  }
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}
