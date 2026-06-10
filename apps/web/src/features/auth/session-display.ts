import { formatChinaDateTime } from "@/lib/time";
import type { SessionRead } from "@/types/auth";

export function formatSessionDateTime(value: string | null | undefined) {
  if (!value) {
    return "尚无记录";
  }
  return formatChinaDateTime(value);
}

export function isActiveSession(session: Pick<SessionRead, "expires_at" | "revoked_at">) {
  return session.revoked_at === null && new Date(session.expires_at).getTime() > Date.now();
}

export function sessionEvidenceItems(session: SessionRead) {
  return [
    { label: "设备", value: session.user_agent ?? "未知浏览器" },
    { label: "IP", value: session.ip_address ?? "未知" },
    { label: "创建时间", value: formatSessionDateTime(session.created_at) },
    { label: "最近使用", value: formatSessionDateTime(session.last_used_at) },
    { label: "过期时间", value: formatSessionDateTime(session.expires_at) },
  ];
}
