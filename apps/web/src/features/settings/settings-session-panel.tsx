import { Button } from "@/components/ui/button";
import { StatusPill } from "@/components/ui/status-pill";
import type { SessionRead } from "@/types/auth";
import type { SettingsOverviewRead } from "@/types/settings";

import { formatDateTime, isActiveSession } from "./settings-format";
import { SettingsEmptyState, SettingsList, SettingsSection } from "./settings-workspace-frame";

type SettingsSessionPanelProps = {
  currentRefreshTokenHint: string | null;
  isRefreshing: boolean;
  onRefresh: () => void;
  onRevoke: (session: SessionRead) => void;
  overview: SettingsOverviewRead | null;
  revokingId: string | null;
};

export function SettingsSessionPanel({
  currentRefreshTokenHint,
  isRefreshing,
  onRefresh,
  onRevoke,
  overview,
  revokingId,
}: SettingsSessionPanelProps) {
  if (!overview) {
    return null;
  }

  return (
    <SettingsSection
      description="登录会话由 refresh token 驱动；撤销陌生设备后，该设备将无法继续刷新访问令牌。"
      title="登录会话"
    >
      <div className="flex flex-wrap items-center gap-3">
        <StatusPill tone={overview.summary.active_session_count > 0 ? "ok" : "neutral"}>
          {overview.summary.active_session_count} 个活跃会话
        </StatusPill>
        <Button disabled={isRefreshing} onClick={onRefresh} type="button" variant="outline">
          {isRefreshing ? "刷新中..." : "刷新"}
        </Button>
      </div>
      {overview.sessions.length > 0 ? (
        <SettingsList>
          {overview.sessions.map((session) => {
            const active = isActiveSession(session);
            const current = session.refresh_token_hint === currentRefreshTokenHint;
            return (
              <article className="p-4" key={session.id}>
                <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
                  <div className="flex flex-col gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-semibold text-foreground">
                        会话尾号 {session.refresh_token_hint}
                      </p>
                      <StatusPill tone={active ? "ok" : "neutral"}>
                        {active ? "活跃" : "已失效"}
                      </StatusPill>
                      {current ? <StatusPill tone="degraded">当前</StatusPill> : null}
                    </div>
                    <dl className="grid gap-2 text-sm text-muted-foreground sm:grid-cols-3">
                      <InfoTerm label="设备" value={session.user_agent ?? "未知浏览器"} />
                      <InfoTerm label="IP" value={session.ip_address ?? "未知"} />
                      <InfoTerm label="创建时间" value={formatDateTime(session.created_at)} />
                    </dl>
                    <dl className="grid gap-2 text-sm text-muted-foreground sm:grid-cols-2">
                      <InfoTerm label="最近使用" value={formatDateTime(session.last_used_at)} />
                      <InfoTerm label="过期时间" value={formatDateTime(session.expires_at)} />
                    </dl>
                  </div>
                  <Button
                    disabled={!active || revokingId === session.id}
                    onClick={() => onRevoke(session)}
                    type="button"
                    variant="outline"
                  >
                    {revokingId === session.id ? "正在撤销..." : current ? "退出此会话" : "撤销"}
                  </Button>
                </div>
              </article>
            );
          })}
        </SettingsList>
      ) : (
        <SettingsEmptyState>当前账号暂无登录会话。</SettingsEmptyState>
      )}
    </SettingsSection>
  );
}

function InfoTerm({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="font-medium text-foreground">{label}</dt>
      <dd className="break-words">{value}</dd>
    </div>
  );
}
