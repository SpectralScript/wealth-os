"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchSessions, revokeSession } from "@/lib/api-client";
import type { SessionRead } from "@/types/auth";

import { useSession } from "./session-context";

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat("en", {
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
      setError(caught instanceof Error ? caught.message : "Failed to load sessions.");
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
      setError(caught instanceof Error ? caught.message : "Failed to revoke session.");
    } finally {
      setRevokingId(null);
    }
  }

  return (
    <section className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Device and session management</CardTitle>
          <CardDescription>
            Review active refresh-token sessions and revoke anything you do not recognize.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center gap-3">
            <StatusPill tone={activeCount > 0 ? "ok" : "neutral"}>{activeCount} active</StatusPill>
            <Button disabled={isLoading} onClick={loadSessions} type="button" variant="outline">
              Refresh
            </Button>
          </div>
          {error ? <p className="rounded-md bg-danger/10 p-3 text-sm text-danger">{error}</p> : null}
          {isLoading ? <p className="text-sm text-muted-foreground">Loading sessions...</p> : null}
          {!isLoading && sessions.length === 0 ? (
            <p className="rounded-md border border-border bg-muted/45 p-4 text-sm text-muted-foreground">
              No login sessions were found for this account.
            </p>
          ) : null}
          <div className="flex flex-col gap-3">
            {sessions.map((session) => {
              const active = isActiveSession(session);
              const current = session.refresh_token_hint === currentRefreshTokenHint;
              return (
                <article
                  className="rounded-lg border border-border bg-white p-4 shadow-panel"
                  key={session.id}
                >
                  <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
                    <div className="flex flex-col gap-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="text-sm font-semibold text-foreground">
                          Session ending in {session.refresh_token_hint}
                        </h2>
                        <StatusPill tone={active ? "ok" : "neutral"}>
                          {active ? "Active" : "Inactive"}
                        </StatusPill>
                        {current ? <StatusPill tone="degraded">Current</StatusPill> : null}
                      </div>
                      <dl className="grid gap-2 text-sm text-muted-foreground sm:grid-cols-3">
                        <div>
                          <dt className="font-medium text-foreground">Device</dt>
                          <dd className="break-words">{session.user_agent ?? "Unknown browser"}</dd>
                        </div>
                        <div>
                          <dt className="font-medium text-foreground">IP</dt>
                          <dd>{session.ip_address ?? "Unknown"}</dd>
                        </div>
                        <div>
                          <dt className="font-medium text-foreground">Created</dt>
                          <dd>{formatDateTime(session.created_at)}</dd>
                        </div>
                      </dl>
                      <dl className="grid gap-2 text-sm text-muted-foreground sm:grid-cols-2">
                        <div>
                          <dt className="font-medium text-foreground">Last used</dt>
                          <dd>{formatDateTime(session.last_used_at)}</dd>
                        </div>
                        <div>
                          <dt className="font-medium text-foreground">Expires</dt>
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
                      {revokingId === session.id ? "Revoking..." : current ? "Sign out here" : "Revoke"}
                    </Button>
                  </div>
                </article>
              );
            })}
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
