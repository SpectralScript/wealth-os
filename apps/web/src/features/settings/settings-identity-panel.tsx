import type { ReactNode } from "react";

import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import type { SettingsOverviewRead } from "@/types/settings";

import { SettingsSection } from "./settings-workspace-frame";

type SettingsIdentityPanelProps = {
  overview: SettingsOverviewRead | null;
};

export function SettingsIdentityPanel({ overview }: SettingsIdentityPanelProps) {
  if (!overview) {
    return null;
  }

  return (
    <>
      <SettingsSection
        description="用户身份用于登录、审计和权限判断；角色决定交易安全开关等敏感操作的可用范围。"
        title="用户身份"
      >
        <div className="grid gap-3 md:grid-cols-2">
          <InfoBlock label="显示名称" value={overview.user.display_name} />
          <InfoBlock label="邮箱" value={overview.user.email} />
          <InfoBlock
            label="账号状态"
            value={overview.user.is_active ? "已启用" : "已停用"}
            badge={
              <StatusPill tone={overview.user.is_active ? "ok" : "failed"}>
                {overview.user.is_active ? "正常" : "停用"}
              </StatusPill>
            }
          />
          <InfoBlock label="角色" value={overview.user.role_names.join("、") || "未分配角色"} />
        </div>
      </SettingsSection>

      <SettingsSection
        description="后续可在这里补充显示名称修改、密码变更和多因素认证；当前版本先保持只读，避免把高风险写操作混入普通状态页。"
        title="安全边界"
      >
        <Card className="bg-muted/20 shadow-none">
          <CardContent className="p-4 text-sm leading-6 text-muted-foreground">
            敏感操作会继续走认证端点和审计日志。管理员、交易员和只读用户的能力边界由后端角色判断，不依赖前端隐藏按钮。
          </CardContent>
        </Card>
      </SettingsSection>
    </>
  );
}

function InfoBlock({
  badge,
  label,
  value,
}: {
  badge?: ReactNode;
  label: string;
  value: string;
}) {
  return (
    <Card className="bg-surface shadow-none">
      <CardContent className="p-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs text-muted-foreground">{label}</p>
            <p className="mt-2 break-words text-sm font-semibold text-foreground">{value}</p>
          </div>
          {badge ? <div className="shrink-0">{badge}</div> : null}
        </div>
      </CardContent>
    </Card>
  );
}
