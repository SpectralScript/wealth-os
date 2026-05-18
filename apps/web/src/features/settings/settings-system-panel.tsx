import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import type { SettingsOverviewRead } from "@/types/settings";

import { formatDateTime, systemTone } from "./settings-format";
import { SettingsSection } from "./settings-workspace-frame";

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
          <InfoBlock label="环境" value={overview.system_status.environment} />
        </div>
        <p className="text-sm text-muted-foreground">
          最近检查 {formatDateTime(overview.system_status.checked_at)}
        </p>
      </SettingsSection>

      <SettingsSection title="运行组件">
        <div className="grid gap-3 md:grid-cols-3">
          <ComponentBlock label="数据保存" value={overview.system_status.database} />
          <ComponentBlock label="备份保护" value={overview.system_status.backups} />
          <ComponentBlock label="服务可用性" value={overview.system_status.deployment} />
        </div>
      </SettingsSection>
    </>
  );
}

function InfoBlock({ label, value }: { label: string; value: string }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-4">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-2 text-sm font-semibold text-foreground">{value}</p>
      </CardContent>
    </Card>
  );
}

function ComponentBlock({
  label,
  value,
}: {
  label: string;
  value: SettingsOverviewRead["system_status"]["database"];
}) {
  return (
    <Card className="bg-surface shadow-none">
      <CardContent className="p-4">
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm font-semibold text-foreground">{label}</p>
          <StatusPill tone={systemTone(value.status)}>{value.status_text}</StatusPill>
        </div>
        <p className="mt-3 text-sm leading-6 text-muted-foreground">{value.message}</p>
      </CardContent>
    </Card>
  );
}
