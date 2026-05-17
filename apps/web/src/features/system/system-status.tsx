"use client";

import { useEffect, useState } from "react";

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

function StatusBlock({
  label,
  value,
}: {
  label: string;
  value: SystemComponentStatus;
}) {
  return (
    <article className="rounded-lg border border-border bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-foreground">{label}</h2>
        <StatusPill tone={toneForStatus(value.status)}>{value.status_text}</StatusPill>
      </div>
      <p className="mt-4 text-sm leading-6 text-muted-foreground">{value.message}</p>
    </article>
  );
}

export function SystemStatus({ accessToken }: SystemStatusProps) {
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
            error: error instanceof Error ? error.message : "系统状态加载失败。",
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
      <section className="rounded-lg border border-border bg-white p-6 text-sm text-muted-foreground shadow-sm">
        请先登录后查看系统状态。
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <StatusPill tone="ok">里程碑 10</StatusPill>
            <h1 className="mt-4 text-3xl font-semibold text-foreground">系统状态</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              查看当前部署环境、数据库连通性、备份接入状态和生产部署提示。
            </p>
          </div>
          {status ? (
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">{status.service}</p>
              <p className="mt-1">{status.environment}</p>
              <p className="mt-1">版本 {status.version}</p>
              <p className="mt-1">{new Date(status.checked_at).toLocaleString("zh-CN")}</p>
            </div>
          ) : null}
        </div>
      </div>

      {state.status === "loading" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          正在加载系统状态...
        </div>
      ) : null}

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      {status ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <StatusBlock label="数据库" value={status.database} />
          <StatusBlock label="备份" value={status.backups} />
          <StatusBlock label="部署" value={status.deployment} />
        </div>
      ) : null}
    </section>
  );
}
