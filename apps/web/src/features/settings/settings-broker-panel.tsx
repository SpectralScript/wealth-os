import type { ComponentProps } from "react";

import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import type { SettingsOverviewRead } from "@/types/settings";

import {
  connectionStatusText,
  connectionTone,
  environmentText,
  formatCapabilities,
  formatDateTime,
  scopeText,
  switchText,
} from "./settings-format";
import { SettingsEmptyState, SettingsList, SettingsSection } from "./settings-workspace-frame";

type SettingsBrokerPanelProps = {
  overview: SettingsOverviewRead | null;
};

export function SettingsBrokerPanel({ overview }: SettingsBrokerPanelProps) {
  if (!overview) {
    return null;
  }

  return (
    <>
      <SettingsSection
        description="券商连接表示系统和交易 adapter 的连接状态、运行环境和可用能力；它不直接代表组合账本现金。"
        title="券商连接"
      >
        {overview.broker_status.connections.length > 0 ? (
          <SettingsList>
            {overview.broker_status.connections.map((connection) => (
              <article className="grid gap-4 p-4 lg:grid-cols-[1fr_0.9fr_1fr]" key={connection.id}>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusPill tone={connectionTone(connection.status)}>
                      {connectionStatusText(connection.status)}
                    </StatusPill>
                    <span className="text-sm font-semibold text-foreground">
                      {connection.display_name}
                    </span>
                  </div>
                  <p className="mt-2 text-sm text-muted-foreground">
                    {connection.broker_type} · {environmentText(connection.environment)}
                  </p>
                </div>
                <div className="text-sm text-muted-foreground">
                  <p className="font-medium text-foreground">可用操作</p>
                  <p className="mt-2">{formatCapabilities(connection.capabilities)}</p>
                </div>
                <div className="text-sm text-muted-foreground">
                  <p className="font-medium text-foreground">最近同步</p>
                  <p className="mt-2">
                    {formatDateTime(connection.last_synced_at ?? connection.updated_at)}
                  </p>
                </div>
              </article>
            ))}
          </SettingsList>
        ) : (
          <SettingsEmptyState>暂无券商连接。</SettingsEmptyState>
        )}
      </SettingsSection>

      <SettingsSection
        description="交易保护用于阻断异常情况下的下单路径；安全开关变更应保留原因并写入审计。"
        title="交易保护"
      >
        <div className="grid gap-3 md:grid-cols-2">
          <ProtectionTile
            label="实盘交易"
            tone={overview.broker_status.live_trading_enabled ? "degraded" : "neutral"}
            value={overview.broker_status.live_trading_enabled ? "已开启" : "未开启"}
          />
          <ProtectionTile
            label="紧急停止"
            tone={overview.broker_status.emergency_stop_active ? "failed" : "ok"}
            value={overview.broker_status.emergency_stop_active ? "已启用" : "未启用"}
          />
        </div>
        {overview.broker_status.safety_switches.length > 0 ? (
          <SettingsList>
            {overview.broker_status.safety_switches.map((safetySwitch) => (
              <article className="grid gap-4 p-4 lg:grid-cols-[0.9fr_1fr_1fr]" key={safetySwitch.id}>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusPill tone={safetySwitch.is_active ? "failed" : "ok"}>
                      {safetySwitch.is_active ? "启用" : "关闭"}
                    </StatusPill>
                    <span className="text-sm font-semibold text-foreground">
                      {scopeText(safetySwitch.scope_type)} · {switchText(safetySwitch.switch_code)}
                    </span>
                  </div>
                  <p className="mt-2 text-sm text-muted-foreground">
                    {safetySwitch.broker_type} · {environmentText(safetySwitch.environment)}
                  </p>
                </div>
                <p className="text-sm leading-6 text-muted-foreground">
                  {safetySwitch.reason ?? "未填写原因。"}
                </p>
                <div className="text-sm text-muted-foreground">
                  <p className="font-medium text-foreground">最近更新</p>
                  <p className="mt-2">{formatDateTime(safetySwitch.updated_at)}</p>
                </div>
              </article>
            ))}
          </SettingsList>
        ) : (
          <SettingsEmptyState>暂无交易保护记录。</SettingsEmptyState>
        )}
      </SettingsSection>
    </>
  );
}

function ProtectionTile({
  label,
  tone,
  value,
}: {
  label: string;
  tone: ComponentProps<typeof StatusPill>["tone"];
  value: string;
}) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-4">
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm font-semibold text-foreground">{label}</p>
          <StatusPill tone={tone}>{value}</StatusPill>
        </div>
      </CardContent>
    </Card>
  );
}
