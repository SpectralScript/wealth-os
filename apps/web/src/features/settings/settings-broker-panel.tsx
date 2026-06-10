import type { ComponentProps } from "react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { EmptyActionGroup } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import type { SettingsOverviewRead } from "@/types/settings";

import {
  brokerTypeText,
  connectionStatusText,
  connectionTone,
  environmentText,
  formatCapabilities,
  formatDateTime,
  scopeText,
  switchText,
} from "./settings-format";
import {
  SettingsEmptyState,
  SettingsList,
  SettingsSection,
  SettingsStatusTile,
} from "./settings-workspace-frame";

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
        description="券商连接表示系统和交易 adapter 的连接状态、运行环境和可用能力；它不直接代表账本账户现金。"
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
                    {brokerTypeText(connection.broker_type)} ·{" "}
                    {environmentText(connection.environment)}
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
          <SettingsEmptyState title="暂无券商连接"
            action={
              <EmptyActionGroup label="券商连接恢复路径">
                <Button asChild size="sm">
                  <Link href="/trading/execution">查看订单执行</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/risk">检查风控与安全</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无券商连接。先确认执行连接，再用风控与安全检查是否允许提交订单。
          </SettingsEmptyState>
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
                    {brokerTypeText(safetySwitch.broker_type)} ·{" "}
                    {environmentText(safetySwitch.environment)}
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
          <SettingsEmptyState title="暂无交易保护记录"
            action={
              <EmptyActionGroup label="交易保护恢复路径">
                <Button asChild size="sm">
                  <Link href="/trading/risk">查看风控与安全</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/execution">查看订单执行</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无交易保护记录。实盘前应确认安全开关和订单执行路径，避免缺少阻断证据。
          </SettingsEmptyState>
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
  return <SettingsStatusTile label={label} status={value} tone={tone} />;
}
