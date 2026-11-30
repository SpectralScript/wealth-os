import type { ReactNode } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";

import { dataLayerLabels } from "./data-layer-labels";

const statusLabels: Record<string, string> = {
  active: "已启用",
  acknowledged: "已确认",
  allowed: "适用",
  blocked: "阻断",
  cancelled: "已取消",
  cancelling: "取消中",
  committed: "已提交",
  degraded: "降级",
  disabled: "已停用",
  enabled: "已启用",
  failed: "失败",
  healthy: "健康",
  inactive: "未启用",
  open: "待处理",
  passed: "通过",
  paused: "已暂停",
  pending: "等待中",
  queued: "排队中",
  ready: "就绪",
  review: "需复核",
  resolved: "已解决",
  running: "运行中",
  skipped: "已跳过",
  succeeded: "成功",
  unhealthy: "异常",
  unknown: "未知",
  waived: "已豁免",
};

const valueLabels: Record<string, string> = {
  acknowledge: "确认问题",
  asset_release: "上游数据资产发布后",
  automation: "自动触发",
  backtest: "回测",
  cancel: "取消运行",
  stored_only: "只读已生成的数据分区",
  check_only: "只检查",
  configure: "配置",
  confidential: "机密",
  create_run: "创建运行",
  cron: "定时（固定时刻）",
  daily: "每日",
  development: "开发环境",
  disable: "停用",
  dimension: "维度数据",
  document: "文档数据",
  domain: "领域内可见",
  enable: "启用",
  end_to_end: "完整流程",
  event: "事件数据",
  extract_only: `只获取 ${dataLayerLabels.source_replica}`,
  fact: "事实数据",
  import: "来源导入",
  ingestion: "来源采集",
  internal: "内部",
  rematerialize: "重新生成数据",
  health_check: "健康检查",
  incremental: "增量更新",
  if_missing_or_stale: "补齐缺失或过期分区",
  interval: "周期（固定间隔）",
  manual: "手动触发",
  market: "市场",
  market_calendar: "定时（交易日历）",
  market_data: "市场数据",
  materialize_only: "只生成目标数据",
  once: "定时（单次）",
  partitions: "指定分区",
  pause: "暂停",
  performance: "绩效分析",
  private: "仅本人可见",
  point_in_time: "按当时可获取的数据",
  production: "生产版",
  public: "公开",
  publish_production: "发布生产版",
  publish_existing: "发布现有版本",
  publish_research: "发布研究版",
  range: "日期范围",
  reopen: "重新打开",
  resolve: "标记已解决",
  retry: "重试",
  replay: "重新处理",
  research: "研究",
  reference: "参考数据",
  restricted: "受限",
  risk: "风险分析",
  snapshot: "固定快照",
  ...dataLayerLabels,
  timeseries: "时序数据",
  transformation: "确定性转换",
  organization: "组织内可见",
  source: `获取 ${dataLayerLabels.source_replica}`,
  trading: "交易",
  trigger: "立即运行",
  update: "更新配置",
  update_credentials: "更新凭证",
  view: "查看",
  view_streams: "查看来源数据流",
  waive: "限期豁免",
};

export function dataPlatformStatusLabel(status: string | null | undefined) {
  return status ? (statusLabels[status.toLowerCase()] ?? status) : "暂无";
}

export function dataPlatformValueLabel(value: string | null | undefined) {
  return value ? (valueLabels[value.toLowerCase()] ?? value) : "暂无";
}

export function dataPlatformEnvironmentLabel(value: string | null | undefined) {
  const labels: Record<string, string> = {
    development: "开发环境",
    production: "生产环境",
    staging: "预发布环境",
    test: "测试环境",
  };
  return value ? (labels[value.toLowerCase()] ?? value) : "暂无";
}

export function dataPlatformStatusTone(status: string | null | undefined): StatusTone {
  const normalized = status?.toLowerCase();
  if (
    [
      "active",
      "acknowledged",
      "allowed",
      "committed",
      "enabled",
      "healthy",
      "passed",
      "ready",
      "resolved",
      "succeeded",
    ].includes(normalized ?? "")
  ) {
    return "ok";
  }
  if (["blocked", "failed", "unhealthy"].includes(normalized ?? "")) {
    return "failed";
  }
  if (
    ["cancelling", "degraded", "open", "pending", "queued", "review", "running"].includes(
      normalized ?? "",
    )
  ) {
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
  return (
    <ApiErrorAlert
      error={error}
      fallbackMessage="无法读取目标数据平台，请稍后重试。"
      fallbackTitle="数据加载失败"
      onRetry={onRetry}
    />
  );
}

export function DataPlatformEmptyState({
  action,
  children,
  title,
}: {
  action?: ReactNode;
  children?: ReactNode;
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

export function formatStandardDataPreviewValue(value: unknown) {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  if (typeof value === "number") {
    return new Intl.NumberFormat("zh-CN", {
      maximumSignificantDigits: 15,
      useGrouping: false,
    }).format(value);
  }
  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}
