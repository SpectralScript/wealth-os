"use client";

import { useEffect, useMemo, useState } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { fetchHealth } from "@/lib/api-client";
import type { HealthResponse, HealthStatus } from "@/types/health";

type HealthState =
  | { status: "loading"; data?: undefined; error?: undefined }
  | { status: "ready"; data: HealthResponse; error?: undefined }
  | { status: "error"; data?: undefined; error: string };

const milestoneCards = [
  {
    title: "市场数据",
    metric: "M0",
    description: "数据源契约、交易日历和 K 线存储会在基础框架后继续接入。",
    tone: "neutral" as const,
  },
  {
    title: "策略研究",
    metric: "M6",
    description: "数据和自选股稳定后，再进入带版本管理的策略研究。",
    tone: "neutral" as const,
  },
  {
    title: "风控闸门",
    metric: "阻断",
    description: "所有交易动作都会经过不可绕过的风控检查。",
    tone: "failed" as const,
  },
  {
    title: "生产运维",
    metric: "M10",
    description: "Docker、备份、健康检查和监控会成为生产发布门禁。",
    tone: "degraded" as const,
  },
];

function toneForStatus(status: HealthStatus | "loading" | "unreachable"): StatusTone {
  if (status === "OK") {
    return "ok";
  }

  if (status === "FAILED" || status === "unreachable") {
    return "failed";
  }

  if (status === "DEGRADED") {
    return "degraded";
  }

  return "neutral";
}

export function FoundationDashboard() {
  const [health, setHealth] = useState<HealthState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    fetchHealth()
      .then((data) => {
        if (mounted) {
          setHealth({ status: "ready", data });
        }
      })
      .catch((error: unknown) => {
        if (mounted) {
          setHealth({
            status: "error",
            error: error instanceof Error ? error.message : "无法连接 API。",
          });
        }
      });

    return () => {
      mounted = false;
    };
  }, []);

  const serviceStatus = useMemo(() => {
    if (health.status === "loading") {
      return { label: "正在检查 API", tone: toneForStatus("loading") };
    }

    if (health.status === "error") {
      return { label: "API 不可达", tone: toneForStatus("unreachable") };
    }

    return { label: health.data.status_text, tone: toneForStatus(health.data.status) };
  }, [health]);

  return (
    <AppShell>
      <section className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel sm:p-8">
          <div className="flex flex-wrap items-center gap-3">
            <StatusPill tone={serviceStatus.tone}>{serviceStatus.label}</StatusPill>
            <span className="text-xs font-medium text-muted-foreground">里程碑 0 基础框架</span>
          </div>
          <div className="mt-8 max-w-3xl">
            <h1 className="text-4xl font-semibold leading-tight text-foreground sm:text-5xl">
              WealthQuant 个人交易系统
            </h1>
            <p className="mt-5 max-w-2xl text-base leading-7 text-muted-foreground sm:text-lg">
              面向长期个人量化工作流的生产级基础，覆盖研究、数据、风控、订单、复盘和运维。
            </p>
          </div>
          <div className="mt-8 grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="text-xs font-semibold uppercase text-muted-foreground">模式</p>
              <p className="mt-2 text-lg font-semibold">系统辅助决策</p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="text-xs font-semibold uppercase text-muted-foreground">交易</p>
              <p className="mt-2 text-lg font-semibold">人工确认</p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="text-xs font-semibold uppercase text-muted-foreground">安全</p>
              <p className="mt-2 text-lg font-semibold">风控优先</p>
            </div>
          </div>
        </div>

        <aside className="rounded-lg border border-border bg-slate-950 p-6 text-white shadow-panel">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-sm font-semibold text-slate-200">运行健康状态</p>
              <p className="mt-1 text-xs text-slate-400">API 契约冒烟检查</p>
            </div>
            <StatusPill tone={serviceStatus.tone}>{serviceStatus.label}</StatusPill>
          </div>

          {health.status === "ready" ? (
            <div className="mt-6 space-y-3">
              {health.data.components.map((component) => (
                <div
                  className="flex items-start justify-between gap-4 rounded-lg border border-white/10 bg-white/5 p-3"
                  key={component.name}
                >
                  <div>
                    <p className="text-sm font-medium text-slate-100">
                      {component.display_name}
                    </p>
                    <p className="mt-1 text-xs leading-5 text-slate-400">{component.message}</p>
                  </div>
                  <StatusPill tone={toneForStatus(component.status)}>{component.status_text}</StatusPill>
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-6 rounded-lg border border-white/10 bg-white/5 p-4 text-sm leading-6 text-slate-300">
              {health.status === "loading" ? "正在等待 API 响应。" : health.error}
            </div>
          )}
        </aside>
      </section>

      <section className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {milestoneCards.map((card) => (
          <article className="rounded-lg border border-border bg-white/88 p-5 shadow-sm" key={card.title}>
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-base font-semibold text-foreground">{card.title}</h2>
              <StatusPill tone={card.tone}>{card.metric}</StatusPill>
            </div>
            <p className="mt-4 text-sm leading-6 text-muted-foreground">{card.description}</p>
          </article>
        ))}
      </section>
    </AppShell>
  );
}
