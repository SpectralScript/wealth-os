"use client";

import { useEffect, useState } from "react";

import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { fetchBrokerStatus } from "@/lib/api-client";
import type {
  BrokerConnectionRead,
  BrokerSafetySwitchRead,
  BrokerStatusRead,
} from "@/types/broker";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type BrokerStatusProps = {
  accessToken: string | null;
};

function connectionStatusLabel(status: string) {
  const labels: Record<string, string> = {
    connected: "已连接",
    disconnected: "未连接",
    error: "异常",
  };
  return labels[status] ?? status;
}

function connectionTone(status: string): StatusTone {
  if (status === "connected") {
    return "ok";
  }
  if (status === "error") {
    return "failed";
  }
  return "neutral";
}

function formatDateTime(value: string | null) {
  return value ? new Date(value).toLocaleString("zh-CN") : "尚未同步";
}

function formatCapabilities(capabilities: Record<string, unknown>) {
  const enabled = Object.entries(capabilities)
    .filter(([, value]) => value === true)
    .map(([key]) => key);
  return enabled.length > 0 ? enabled.join(" / ") : "未声明能力";
}

function ConnectionRow({ connection }: { connection: BrokerConnectionRead }) {
  return (
    <article className="grid gap-4 px-5 py-4 lg:grid-cols-[1fr_0.8fr_1fr]">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill tone={connectionTone(connection.status)}>
            {connectionStatusLabel(connection.status)}
          </StatusPill>
          <span className="text-sm font-semibold text-foreground">{connection.display_name}</span>
        </div>
        <p className="mt-2 text-sm text-muted-foreground">
          {connection.broker_type} / {connection.environment}
        </p>
      </div>
      <div className="text-sm text-muted-foreground">
        <p className="font-medium text-foreground">能力</p>
        <p className="mt-2">{formatCapabilities(connection.capabilities)}</p>
      </div>
      <div className="text-sm text-muted-foreground">
        <p className="font-medium text-foreground">最近同步</p>
        <p className="mt-2">{formatDateTime(connection.last_synced_at ?? connection.updated_at)}</p>
      </div>
    </article>
  );
}

function SafetySwitchRow({ safetySwitch }: { safetySwitch: BrokerSafetySwitchRead }) {
  return (
    <article className="grid gap-4 px-5 py-4 lg:grid-cols-[0.9fr_1fr_1fr]">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill tone={safetySwitch.is_active ? "failed" : "ok"}>
            {safetySwitch.is_active ? "启用" : "关闭"}
          </StatusPill>
          <span className="text-sm font-semibold text-foreground">
            {safetySwitch.scope_type} · {safetySwitch.switch_code}
          </span>
        </div>
        <p className="mt-2 text-sm text-muted-foreground">
          {safetySwitch.broker_type} / {safetySwitch.environment}
        </p>
      </div>
      <p className="text-sm leading-6 text-muted-foreground">
        {safetySwitch.reason ?? "未填写原因。"}
      </p>
      <div className="text-sm text-muted-foreground">
        <p className="font-medium text-foreground">最近更新时间</p>
        <p className="mt-2">{formatDateTime(safetySwitch.updated_at)}</p>
      </div>
    </article>
  );
}

export function BrokerStatus({ accessToken }: BrokerStatusProps) {
  const [brokerStatus, setBrokerStatus] = useState<BrokerStatusRead | null>(null);
  const [state, setState] = useState<LoadState>({ status: "idle" });

  useEffect(() => {
    let mounted = true;

    async function loadBrokerStatus() {
      if (!accessToken) {
        setState({ status: "idle" });
        return;
      }
      setState({ status: "loading" });
      try {
        const nextStatus = await fetchBrokerStatus(accessToken);
        if (!mounted) {
          return;
        }
        setBrokerStatus(nextStatus);
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "券商状态加载失败。",
          });
        }
      }
    }

    void loadBrokerStatus();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  if (!accessToken) {
    return (
      <section className="rounded-lg border border-border bg-white p-6 text-sm text-muted-foreground shadow-sm">
        请先登录后查看券商状态。
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <StatusPill tone="degraded">里程碑 12</StatusPill>
            <h1 className="mt-4 text-3xl font-semibold text-foreground">券商状态</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              查看券商连接、实盘写入总开关和紧急停止状态。当前阶段用于小资金实盘前置检查，
              不默认开放真实券商写入。
            </p>
          </div>
          {brokerStatus ? (
            <div className="flex flex-col items-start gap-2 text-sm md:items-end">
              <StatusPill tone={brokerStatus.live_trading_enabled ? "degraded" : "neutral"}>
                {brokerStatus.live_trading_enabled ? "实盘写入开启" : "实盘写入关闭"}
              </StatusPill>
              <StatusPill tone={brokerStatus.emergency_stop_active ? "failed" : "ok"}>
                {brokerStatus.emergency_stop_active ? "紧急停止已启用" : "紧急停止未启用"}
              </StatusPill>
            </div>
          ) : null}
        </div>
      </div>

      {state.status === "loading" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          正在加载券商状态...
        </div>
      ) : null}

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      {brokerStatus ? (
        <div className="grid gap-6">
          <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
            <div className="border-b border-border px-5 py-4">
              <h2 className="text-lg font-semibold text-foreground">券商连接</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                当前用户可用的券商或 paper adapter 连接。
              </p>
            </div>
            {brokerStatus.connections.length > 0 ? (
              <div className="divide-y divide-border">
                {brokerStatus.connections.map((connection) => (
                  <ConnectionRow connection={connection} key={connection.id} />
                ))}
              </div>
            ) : (
              <div className="px-5 py-6 text-sm text-muted-foreground">暂无券商连接。</div>
            )}
          </section>

          <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
            <div className="border-b border-border px-5 py-4">
              <h2 className="text-lg font-semibold text-foreground">安全开关</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                展示全局、组合和 adapter 级别的紧急停止与安全门状态。
              </p>
            </div>
            {brokerStatus.safety_switches.length > 0 ? (
              <div className="divide-y divide-border">
                {brokerStatus.safety_switches.map((safetySwitch) => (
                  <SafetySwitchRow key={safetySwitch.id} safetySwitch={safetySwitch} />
                ))}
              </div>
            ) : (
              <div className="px-5 py-6 text-sm text-muted-foreground">暂无安全开关。</div>
            )}
          </section>
        </div>
      ) : null}
    </section>
  );
}
