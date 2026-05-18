"use client";

import { useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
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
  showIntro?: boolean;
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

function environmentLabel(environment: string) {
  const labels: Record<string, string> = {
    live: "实盘",
    paper: "模拟",
    sandbox: "模拟",
    test: "模拟",
  };
  return labels[environment] ?? environment;
}

function scopeLabel(scopeType: string) {
  const labels: Record<string, string> = {
    account: "账户",
    global: "全局",
    portfolio: "组合",
  };
  return labels[scopeType] ?? scopeType;
}

function switchLabel(switchCode: string) {
  const labels: Record<string, string> = {
    emergency_stop: "紧急停止",
    live_trading_disabled: "暂停实盘",
  };
  return labels[switchCode] ?? switchCode;
}

function formatCapabilities(capabilities: Record<string, unknown>) {
  const labels: Record<string, string> = {
    cancel_order: "撤单",
    place_order: "下单",
    query_account: "账户查询",
    query_orders: "订单查询",
    query_positions: "持仓查询",
  };
  const enabled = Object.entries(capabilities)
    .filter(([, value]) => value === true)
    .map(([key]) => labels[key] ?? key);
  return enabled.length > 0 ? enabled.join(" / ") : "未开启交易能力";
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
          {connection.broker_type} / {environmentLabel(connection.environment)}
        </p>
      </div>
      <div className="text-sm text-muted-foreground">
        <p className="font-medium text-foreground">可用操作</p>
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
            {scopeLabel(safetySwitch.scope_type)} · {switchLabel(safetySwitch.switch_code)}
          </span>
        </div>
        <p className="mt-2 text-sm text-muted-foreground">
          {safetySwitch.broker_type} / {environmentLabel(safetySwitch.environment)}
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

export function BrokerStatus({ accessToken, showIntro = true }: BrokerStatusProps) {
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
            error: error instanceof Error ? error.message : "交易账户加载失败。",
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
      <Card>
        <CardContent className="p-6">
          <EmptyState>请先登录后查看交易账户。</EmptyState>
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
                <StatusPill tone="degraded">账户连接</StatusPill>
                <h1 className="mt-4 text-3xl font-semibold text-foreground">交易账户</h1>
                <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                  查看交易账户连接、实盘权限和紧急停止状态，确认账户准备好后再处理订单。
                </p>
              </div>
              {brokerStatus ? (
                <div className="flex flex-col items-start gap-2 text-sm md:items-end">
                  <StatusPill tone={brokerStatus.live_trading_enabled ? "degraded" : "neutral"}>
                    {brokerStatus.live_trading_enabled ? "实盘交易已开启" : "实盘交易未开启"}
                  </StatusPill>
                  <StatusPill tone={brokerStatus.emergency_stop_active ? "failed" : "ok"}>
                    {brokerStatus.emergency_stop_active ? "紧急停止已启用" : "紧急停止未启用"}
                  </StatusPill>
                </div>
              ) : null}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "loading" ? (
        <Card>
          <CardContent className="p-5">
            <LoadingState>正在加载交易账户...</LoadingState>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "error" ? (
        <Alert variant="destructive">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {brokerStatus ? (
        <div className="grid gap-6">
          <Card className="overflow-hidden">
            <CardHeader className="border-b border-border px-5 py-4">
              <CardTitle className="text-lg">账户连接</CardTitle>
              <CardDescription>当前可用的交易账户连接和最近同步时间。</CardDescription>
            </CardHeader>
            {brokerStatus.connections.length > 0 ? (
              <div className="divide-y divide-border">
                {brokerStatus.connections.map((connection) => (
                  <ConnectionRow connection={connection} key={connection.id} />
                ))}
              </div>
            ) : (
              <CardContent className="p-5">
                <EmptyState>暂无券商连接。</EmptyState>
              </CardContent>
            )}
          </Card>

          <Card className="overflow-hidden">
            <CardHeader className="border-b border-border px-5 py-4">
              <CardTitle className="text-lg">交易保护</CardTitle>
              <CardDescription>展示紧急停止和账户级保护状态，避免在异常情况下继续交易。</CardDescription>
            </CardHeader>
            {brokerStatus.safety_switches.length > 0 ? (
              <div className="divide-y divide-border">
                {brokerStatus.safety_switches.map((safetySwitch) => (
                  <SafetySwitchRow key={safetySwitch.id} safetySwitch={safetySwitch} />
                ))}
              </div>
            ) : (
              <CardContent className="p-5">
                <EmptyState>暂无交易保护记录。</EmptyState>
              </CardContent>
            )}
          </Card>
        </div>
      ) : null}
    </section>
  );
}
