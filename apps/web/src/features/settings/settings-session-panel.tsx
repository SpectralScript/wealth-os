import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { EvidenceList } from "@/components/layout/evidence-list";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { isActiveSession, sessionEvidenceItems } from "@/features/auth/session-display";
import type { SessionRead } from "@/types/auth";
import type { SettingsOverviewRead } from "@/types/settings";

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
      <InlineGroup spacing="default">
        <StatusPill tone={overview.summary.active_session_count > 0 ? "ok" : "neutral"}>
          {overview.summary.active_session_count} 个活跃会话
        </StatusPill>
        <Button disabled={isRefreshing} onClick={onRefresh} type="button" variant="outline">
          {isRefreshing ? "刷新中..." : "刷新"}
        </Button>
      </InlineGroup>
      {overview.sessions.length > 0 ? (
        <SettingsList>
          {overview.sessions.map((session) => {
            const active = isActiveSession(session);
            const current = session.refresh_token_hint === currentRefreshTokenHint;
            return (
              <article className="p-4" key={session.id}>
                <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
                  <ContentLayout spacing="compact">
                    <InlineGroup>
                      <p className="text-sm font-semibold text-foreground">
                        会话尾号 {session.refresh_token_hint}
                      </p>
                      <StatusPill tone={active ? "ok" : "neutral"}>
                        {active ? "活跃" : "已失效"}
                      </StatusPill>
                      {current ? <StatusPill tone="degraded">当前</StatusPill> : null}
                    </InlineGroup>
                    <EvidenceList
                      className="border-0 bg-transparent p-0"
                      emptyTitle="暂无会话证据"
                      gridClassName="sm:grid-cols-2 xl:grid-cols-5"
                      itemClassName="border-0 bg-muted/20"
                      items={sessionEvidenceItems(session)}
                    />
                  </ContentLayout>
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
        <SettingsEmptyState
          title="暂无登录会话"
          action={
            <EmptyActionGroup label="登录会话恢复路径">
              <Button disabled={isRefreshing} onClick={onRefresh} size="sm" type="button" variant="outline">
                {isRefreshing ? "刷新中..." : "重新检查会话"}
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link href="/settings/security">查看账户安全</Link>
              </Button>
            </EmptyActionGroup>
          }
        >
          当前账号暂无登录会话。
        </SettingsEmptyState>
      )}
    </SettingsSection>
  );
}
