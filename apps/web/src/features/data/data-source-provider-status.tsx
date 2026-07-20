import { StatusPill } from "@/components/ui/status-pill";
import type {
  DataProviderCatalogItemRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import { jobStatusText, toneForHealth } from "./data-format";

export function DataSourceProviderHealthPill({
  providerRecord,
}: {
  providerRecord: DataProviderWithHealthRead | undefined;
}) {
  const tone = providerRecord
    ? toneForHealth(providerRecord.health?.status ?? (providerRecord.is_active ? "READY" : null))
    : "neutral";

  return <StatusPill tone={tone}>{providerHealthText(providerRecord)}</StatusPill>;
}

export function providerHealthText(providerRecord: DataProviderWithHealthRead | undefined) {
  if (!providerRecord) {
    return "未注册";
  }
  if (!providerRecord.is_active) {
    return "已停用";
  }
  if (!providerRecord.health) {
    return "未测试";
  }
  return jobStatusText(providerRecord.health.status.toLowerCase());
}

export function nextProviderActionText(
  provider: DataProviderCatalogItemRead,
  providerRecord: DataProviderWithHealthRead | undefined,
) {
  if (!providerRecord) {
    return isPublicProvider(provider)
      ? "先测试连接，系统会自动注册公开数据源。"
      : "先保存配置，再测试连接。";
  }
  return providerRecord.next_action;
}

export function isPublicProvider(provider: DataProviderCatalogItemRead) {
  return provider.auth_type === "none" || provider.auth_type === "official_publication";
}

export function healthStatusMessage(providerRecord: DataProviderWithHealthRead | undefined) {
  if (!providerRecord) {
    return "暂无探活记录";
  }
  return providerRecord.health?.failure_reason ?? providerRecord.health?.message ?? "暂无说明";
}

export function healthDetailText(details: Record<string, unknown> | undefined, key: string) {
  const value = details?.[key];
  if (value === null || value === undefined || value === "") {
    return "暂无记录";
  }
  return String(value);
}

export function failureKindText(details: Record<string, unknown> | undefined) {
  const value = details?.failure_kind;
  if (value === null || value === undefined || value === "") {
    return "暂无记录";
  }
  const labels: Record<string, string> = {
    missing_credentials: "凭证缺失",
    provider_probe_failed: "探活请求失败",
  };
  return labels[String(value)] ?? String(value);
}

export function providerTypeText(providerType: string) {
  const labels: Record<string, string> = {
    announcement: "公告资讯",
    global: "全球补充",
    licensed: "授权数据",
    market_data: "行情数据",
    official_disclosure: "正式披露",
    primary: "主要来源",
    public: "公开来源",
  };

  return labels[providerType] ?? "自定义类型";
}

export function authTypeText(authType: string) {
  const labels: Record<string, string> = {
    api_key: "API Key",
    custom: "自定义认证",
    licensed_subscription: "商业订阅",
    none: "无需认证",
    official_publication: "官方公开文件",
    token: "Token",
  };

  return labels[authType] ?? "自定义认证";
}
