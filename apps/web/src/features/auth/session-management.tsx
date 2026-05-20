"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchSessions, revokeSession } from "@/lib/api-client";
import type { SessionRead } from "@/types/auth";

import { useSession } from "./session-context";

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function isActiveSession(session: SessionRead) {
  return session.revoked_at === null && new Date(session.expires_at).getTime() > Date.now();
}

export function SessionManagement() {
  const router = useRouter();
  const { accessToken, currentRefreshTokenHint, signOut } = useSession();
  const [sessions, setSessions] = useState<SessionRead[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [revokingId, setRevokingId] = useState<string | null>(null);

  const activeCount = useMemo(() => sessions.filter(isActiveSession).length, [sessions]);

  const loadSessions = useCallback(async () => {
    if (!accessToken) {
      return;
    }
    setError(null);
    setIsLoading(true);
    try {
      setSessions(await fetchSessions(accessToken));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "加载会话失败。");
    } finally {
      setIsLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  async function handleRevoke(session: SessionRead) {
    if (!accessToken) {
      return;
    }

    setRevokingId(session.id);
    setError(null);
    try {
      await revokeSession(accessToken, session.id);
      if (session.refresh_token_hint === currentRefreshTokenHint) {
        await signOut();
        router.replace("/login");
        return;
      }
      await loadSessions();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "撤销会话失败。");
    } finally {
      setRevokingId(null);
    }
  }

  return (
    <section className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>设备与会话管理</CardTitle>
          <CardDescription>
            查看当前 refresh token 会话，并撤销任何不认识的设备。
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <StatusPill tone={activeCount > 0 ? "ok" : "neutral"}>{activeCount} 个活跃会话</StatusPill>
            <Button disabled={isLoading} onClick={loadSessions} type="button" variant="outline">
              刷新
            </Button>
          </div>
          {error ? (
            <Alert variant="destructive">
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          ) : null}
          {isLoading ? <LoadingState>正在加载会话...</LoadingState> : null}
          {!isLoading && sessions.length === 0 ? (
            <EmptyState>当前账号暂无登录会话。</EmptyState>
          ) : null}
          <div className="flex flex-col gap-3">
            {sessions.map((session) => {
              const active = isActiveSession(session);
              const current = session.refresh_token_hint === currentRefreshTokenHint;
              return (
                <Card className="bg-muted/20 shadow-none" key={session.id}>
                  <CardContent className="p-4">
                    <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
                      <div className="flex flex-col gap-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="text-sm font-semibold text-foreground">
                            会话尾号 {session.refresh_token_hint}
                          </h2>
                          <StatusPill tone={active ? "ok" : "neutral"}>
                            {active ? "活跃" : "已失效"}
                          </StatusPill>
                          {current ? <StatusPill tone="degraded">当前</StatusPill> : null}
                        </div>
                        <dl className="grid gap-2 text-sm text-muted-foreground sm:grid-cols-3">
                          <div>
                            <dt className="font-medium text-foreground">设备</dt>
                            <dd className="break-words">{session.user_agent ?? "未知浏览器"}</dd>
                          </div>
                          <div>
                            <dt className="font-medium text-foreground">IP</dt>
                            <dd>{session.ip_address ?? "未知"}</dd>
                          </div>
                          <div>
                            <dt className="font-medium text-foreground">创建时间</dt>
                            <dd>{formatDateTime(session.created_at)}</dd>
                          </div>
                        </dl>
                        <dl className="grid gap-2 text-sm text-muted-foreground sm:grid-cols-2">
                          <div>
                            <dt className="font-medium text-foreground">最近使用</dt>
                            <dd>{formatDateTime(session.last_used_at)}</dd>
                          </div>
                          <div>
                            <dt className="font-medium text-foreground">过期时间</dt>
                            <dd>{formatDateTime(session.expires_at)}</dd>
                          </div>
                        </dl>
                      </div>
                      <Button
                        disabled={!active || revokingId === session.id}
                        onClick={() => void handleRevoke(session)}
                        type="button"
                        variant="outline"
                      >
                        {revokingId === session.id ? "正在撤销..." : current ? "退出此会话" : "撤销"}
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
