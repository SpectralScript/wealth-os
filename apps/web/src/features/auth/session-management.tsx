"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { EvidenceList } from "@/components/layout/evidence-list";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchSessions, revokeSession } from "@/lib/api-client";
import type { SessionRead } from "@/types/auth";

import { isActiveSession, sessionEvidenceItems } from "./session-display";
import { useSession } from "./session-context";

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
            <EmptyState
              title="暂无登录会话"
              action={
                <EmptyActionGroup label="登录会话恢复路径">
                  <Button disabled={isLoading} onClick={loadSessions} size="sm" type="button" variant="outline">
                    重新检查会话
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/settings/account-security">查看账户安全</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              当前账号暂无登录会话。
            </EmptyState>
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
                        <EvidenceList
                          className="border-0 bg-transparent p-0"
                          emptyTitle="暂无会话证据"
                          gridClassName="sm:grid-cols-2 xl:grid-cols-5"
                          itemClassName="border-0 bg-muted/20"
                          items={sessionEvidenceItems(session)}
                        />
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
