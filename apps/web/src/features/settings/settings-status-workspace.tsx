"use client";

import { useQuery } from "@tanstack/react-query";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { useSession } from "@/features/auth/session-context";
import { fetchSettingsOverview } from "@/lib/api/settings";

import { formatDateTime, isActiveSession, systemTone } from "./settings-format";

const titles = { security: "账户与安全", activity: "活动与审计", backups: "备份与恢复" };

export function SettingsStatusWorkspace({ workspace }: { workspace: keyof typeof titles }) {
  const { accessToken, user, currentRefreshTokenHint } = useSession();
  const query = useQuery({
    queryKey: ["settings-overview", user?.id, user?.roles],
    queryFn: () => fetchSettingsOverview(accessToken!),
    enabled: Boolean(accessToken && user),
    retry: false,
  });
  const overview = query.data;
  const backup = overview?.system_status.backups;
  return (
    <WorkspacePage
      title={titles[workspace]}
      actionItems={
        workspace === "backups"
          ? [{ href: "/tasks/overview", label: "查看运行健康" }]
          : workspace === "activity"
            ? [
                { href: "/decisions/records", label: "查看决策记录" },
                { href: "/tasks/search", label: "检索程序运行" },
              ]
            : [{ href: "/settings/activity", label: "查看登录活动" }]
      }
    >
      {query.isError ? (
        <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
      ) : !overview || !backup ? (
        <LoadingState>正在读取账户与系统状态</LoadingState>
      ) : workspace === "backups" ? (
        <Card>
          <CardHeading
            level={2}
            title="备份保护"
            actions={<StatusPill tone={systemTone(backup.status)}>{backup.status_text}</StatusPill>}
          />
          <CardContent layout="stack">
            <p>{backup.message}</p>
            <p className="text-sm text-muted-foreground">
              最近检查 {formatDateTime(overview.system_status.checked_at)} ·
              此处仅展示检查结果，暂不支持执行恢复。
            </p>
          </CardContent>
        </Card>
      ) : (
        <>
          {workspace === "security" && (
            <Card>
              <CardHeading level={2} title="当前账户" />
              <CardContent>
                <FactGrid
                  facts={[
                    { label: "显示名称", value: overview.user.display_name },
                    { label: "账户状态", value: overview.user.is_active ? "已启用" : "已停用" },
                    { label: "角色", value: overview.user.role_names.join("、") || "未分配" },
                    { label: "活跃会话", value: overview.summary.active_session_count },
                  ]}
                />
              </CardContent>
            </Card>
          )}
          <Card>
            <CardHeading
              level={2}
              title={workspace === "security" ? "活跃登录会话" : "登录活动"}
              description={
                workspace === "activity" ? "按会话最近使用时间排列，仅包含本账户的登录记录。" : undefined
              }
            />
            <CardContent>
              <SessionTable
                sessions={overview.sessions.filter(
                  (session) => workspace === "activity" || isActiveSession(session),
                )}
                current={currentRefreshTokenHint}
              />
            </CardContent>
          </Card>
        </>
      )}
    </WorkspacePage>
  );
}

function SessionTable({
  sessions,
  current,
}: {
  sessions: Awaited<ReturnType<typeof fetchSettingsOverview>>["sessions"];
  current: string | null;
}) {
  if (!sessions.length) return <EmptyState title="暂无匹配的登录记录" />;
  return (
    <WorkspaceBoardTable
      label="登录会话"
      pageSize={10}
      rowKey={(row) => row.id}
      rows={[...sessions].sort((a, b) => Date.parse(b.last_used_at) - Date.parse(a.last_used_at))}
      columns={[
        { id: "last", label: "最近使用", render: (row) => formatDateTime(row.last_used_at) },
        {
          id: "state",
          label: "状态",
          render: (row) =>
            row.revoked_at
              ? "已撤销"
              : !isActiveSession(row)
                ? "已过期"
                : current === row.refresh_token_hint
                  ? "当前会话"
                  : "活跃",
        },
        {
          id: "device",
          label: "设备",
          render: (row) => (
            <span className="block max-w-sm whitespace-normal break-words">
              {row.user_agent || "未知设备"}
            </span>
          ),
        },
        { id: "created", label: "登录时间", render: (row) => formatDateTime(row.created_at) },
        { id: "expires", label: "到期时间", detail: true, render: (row) => formatDateTime(row.expires_at) },
      ]}
    />
  );
}
