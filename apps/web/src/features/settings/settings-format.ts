import type { StatusTone } from "@/components/ui/status-pill";
import { formatChinaDateTime } from "@/lib/time";
import type { SystemComponentStatus } from "@/types/system";

export function formatDateTime(value: string | null | undefined) {
  if (!value) {
    return "尚无记录";
  }
  return formatChinaDateTime(value);
}

export function formatMoney(value: string | number | null | undefined) {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return "-";
  }
  return parsed.toLocaleString("zh-CN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export function isActiveSession(value: { expires_at: string; revoked_at: string | null }) {
  return value.revoked_at === null && new Date(value.expires_at).getTime() > Date.now();
}

export function systemTone(status: SystemComponentStatus["status"]): StatusTone {
  const tones: Record<SystemComponentStatus["status"], StatusTone> = {
    failed: "failed",
    ok: "ok",
    unknown: "neutral",
    warning: "degraded",
  };
  return tones[status];
}

export function systemEnvironmentText(environment: string) {
  const labels: Record<string, string> = {
    development: "开发环境",
    local: "本地环境",
    production: "生产环境",
    staging: "预发环境",
    test: "测试环境",
  };
  return labels[environment] ?? environment;
}

export function accountTypeText(accountType: string) {
  const labels: Record<string, string> = {
    cash: "现金账户",
    margin: "信用账户",
    paper: "模拟账户",
  };
  return labels[accountType] ?? accountType;
}
