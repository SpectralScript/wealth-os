import type { SettingsOverviewRead } from "@/types/settings";

import { formatDateTime, systemEnvironmentText, systemTone } from "./settings-format";
import { SettingsInfoTile, SettingsSection, SettingsStatusTile } from "./settings-workspace-frame";

type SettingsSystemPanelProps = {
  overview: SettingsOverviewRead | null;
};

export function SettingsSystemPanel({ overview }: SettingsSystemPanelProps) {
  if (!overview) {
    return null;
  }

  return (
    <>
      <SettingsSection
        description="系统运行状态用于确认数据保存、备份保护和服务可用性，是低频但高优先级的检查入口。"
        title="服务信息"
      >
        <div className="grid gap-3 md:grid-cols-3">
          <InfoBlock label="服务" value={overview.system_status.service} />
          <InfoBlock label="版本" value={overview.system_status.version} />
          <InfoBlock label="环境" value={systemEnvironmentText(overview.system_status.environment)} />
        </div>
        <p className="text-sm text-muted-foreground">
          最近检查 {formatDateTime(overview.system_status.checked_at)}
        </p>
      </SettingsSection>

      <SettingsSection title="运行组件">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
          <ComponentBlock label="数据保存" value={overview.system_status.database} />
          <ComponentBlock label="备份保护" value={overview.system_status.backups} />
          <ComponentBlock label="服务可用性" value={overview.system_status.deployment} />
          <ComponentBlock
            label="旧策略告警"
            value={overview.system_status.strategy_health_alerting}
          />
          <ComponentBlock label="量化运行时" value={overview.system_status.quant_runtime} />
        </div>
      </SettingsSection>
    </>
  );
}

function InfoBlock({ label, value }: { label: string; value: string }) {
  return <SettingsInfoTile label={label} value={value} />;
}

function ComponentBlock({
  label,
  value,
}: {
  label: string;
  value: SettingsOverviewRead["system_status"]["database"];
}) {
  return (
    <SettingsStatusTile
      detail={value.message}
      label={label}
      status={value.status_text}
      tone={systemTone(value.status)}
    />
  );
}
