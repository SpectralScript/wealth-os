"use client";

import { useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { fetchSystemStatus } from "@/lib/api-client";
import type { SystemComponentStatus, SystemStatusResponse } from "@/types/system";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type SystemStatusProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

function toneForStatus(status: SystemComponentStatus["status"]): StatusTone {
  const tones: Record<SystemComponentStatus["status"], StatusTone> = {
    failed: "failed",
    ok: "ok",
    unknown: "neutral",
    warning: "degraded",
  };
  return tones[status];
}

function messageForStatus(value: SystemComponentStatus, fallback: string) {
  if (value.status === "ok") {
    return fallback;
  }
  return value.message;
}

function StatusBlock({
  label,
  value,
  message,
}: {
  label: string;
  value: SystemComponentStatus;
  message: string;
}) {
  return (
    <Card>
      <CardHeader className="flex-row items-center justify-between gap-3 p-5">
        <CardTitle className="text-base">{label}</CardTitle>
        <StatusPill tone={toneForStatus(value.status)}>{value.status_text}</StatusPill>
      </CardHeader>
      <CardContent className="px-5 pb-5 pt-0 text-sm leading-6 text-muted-foreground">
        {message}
      </CardContent>
    </Card>
  );
}

export function SystemStatus({ accessToken, showIntro = true }: SystemStatusProps) {
  const [status, setStatus] = useState<SystemStatusResponse | null>(null);
  const [state, setState] = useState<LoadState>({ status: "idle" });

  useEffect(() => {
    let mounted = true;

    async function loadStatus() {
      if (!accessToken) {
        setState({ status: "idle" });
        return;
      }
      setState({ status: "loading" });
      try {
        const nextStatus = await fetchSystemStatus(accessToken);
        if (!mounted) {
          return;
        }
        setStatus(nextStatus);
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "服务保障信息加载失败。",
          });
        }
      }
    }

    void loadStatus();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6">
          <EmptyState>请先登录后查看服务保障。</EmptyState>
        </CardContent>
      </Card>
    );
  }

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <StatusPill tone="ok">服务保障</StatusPill>
                <h1 className="mt-4 text-3xl font-semibold text-foreground">账户与服务</h1>
                <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                  查看数据保存、备份保护和服务可用性，确认个人投资记录可以稳定访问。
                </p>
              </div>
              {status ? (
                <div className="text-right text-sm text-muted-foreground">
                  <p className="font-medium text-foreground">{status.service}</p>
                  <p className="mt-1">
                    最近检查 {new Date(status.checked_at).toLocaleString("zh-CN")}
                  </p>
                </div>
              ) : null}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "loading" ? (
        <Card>
          <CardContent className="p-5">
            <LoadingState>正在加载服务保障...</LoadingState>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "error" ? (
        <Alert variant="destructive">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {status ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <StatusBlock
            label="数据保存"
            message={messageForStatus(status.database, "投资记录和账户数据可以正常读取。")}
            value={status.database}
          />
          <StatusBlock
            label="备份保护"
            message={messageForStatus(status.backups, "备份保护已就绪，关键记录会按计划保留。")}
            value={status.backups}
          />
          <StatusBlock
            label="服务可用性"
            message={messageForStatus(status.deployment, "当前服务配置正常，可以继续使用。")}
            value={status.deployment}
          />
        </div>
      ) : null}
    </section>
  );
}
