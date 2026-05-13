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
    title: "Market Data",
    metric: "M0",
    description: "Provider contracts, calendars, and bar storage come after the foundation.",
    tone: "neutral" as const,
  },
  {
    title: "Strategy Lab",
    metric: "M6",
    description: "Versioned strategy research starts after data and watchlists are stable.",
    tone: "neutral" as const,
  },
  {
    title: "Risk Gate",
    metric: "BLOCK",
    description: "Trading actions will pass through non-bypassable risk checks.",
    tone: "failed" as const,
  },
  {
    title: "Operations",
    metric: "M10",
    description: "Docker, backups, health checks, and monitoring become production gates.",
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
            error: error instanceof Error ? error.message : "Unable to reach API.",
          });
        }
      });

    return () => {
      mounted = false;
    };
  }, []);

  const serviceStatus = useMemo(() => {
    if (health.status === "loading") {
      return { label: "Checking API", tone: toneForStatus("loading") };
    }

    if (health.status === "error") {
      return { label: "API unreachable", tone: toneForStatus("unreachable") };
    }

    return { label: health.data.status, tone: toneForStatus(health.data.status) };
  }, [health]);

  return (
    <AppShell>
      <section className="grid gap-6 lg:grid-cols-[1.15fr_0.85fr]">
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel sm:p-8">
          <div className="flex flex-wrap items-center gap-3">
            <StatusPill tone={serviceStatus.tone}>{serviceStatus.label}</StatusPill>
            <span className="text-xs font-medium text-muted-foreground">Milestone 0 foundation</span>
          </div>
          <div className="mt-8 max-w-3xl">
            <h1 className="text-4xl font-semibold leading-tight text-foreground sm:text-5xl">
              WealthQuant Personal Trading System
            </h1>
            <p className="mt-5 max-w-2xl text-base leading-7 text-muted-foreground sm:text-lg">
              A production-minded base for long-horizon personal quant workflows across research,
              data, risk, orders, review, and operations.
            </p>
          </div>
          <div className="mt-8 grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="text-xs font-semibold uppercase text-muted-foreground">Mode</p>
              <p className="mt-2 text-lg font-semibold">Assisted decisions</p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="text-xs font-semibold uppercase text-muted-foreground">Trading</p>
              <p className="mt-2 text-lg font-semibold">Manual approval</p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="text-xs font-semibold uppercase text-muted-foreground">Safety</p>
              <p className="mt-2 text-lg font-semibold">Risk first</p>
            </div>
          </div>
        </div>

        <aside className="rounded-lg border border-border bg-slate-950 p-6 text-white shadow-panel">
          <div className="flex items-center justify-between gap-4">
            <div>
              <p className="text-sm font-semibold text-slate-200">Runtime health</p>
              <p className="mt-1 text-xs text-slate-400">API contract smoke check</p>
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
                    <p className="text-sm font-medium text-slate-100">{component.name}</p>
                    <p className="mt-1 text-xs leading-5 text-slate-400">{component.message}</p>
                  </div>
                  <StatusPill tone={toneForStatus(component.status)}>{component.status}</StatusPill>
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-6 rounded-lg border border-white/10 bg-white/5 p-4 text-sm leading-6 text-slate-300">
              {health.status === "loading" ? "Waiting for API response." : health.error}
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
