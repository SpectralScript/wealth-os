import type { ComponentProps } from "react";

import { ActionList } from "@/components/layout/action-list";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { SettingsOverviewRead } from "@/types/settings";

import { buildSettingsActionItems } from "./settings-action-model";
import { accountTypeText, systemTone } from "./settings-format";
import { SettingsMetric, SettingsSection, SettingsStatusTile } from "./settings-workspace-frame";

type SettingsOverviewPanelProps = {
  overview: SettingsOverviewRead | null;
};

export function SettingsOverviewPanel({ overview }: SettingsOverviewPanelProps) {
  if (!overview) {
    return null;
  }

  const primaryAccount = overview.accounts[0] ?? null;
  const hasSystemIssues = overview.summary.system_issue_count > 0;

  return (
    <>
      <SettingsSection title="状态摘要">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <SettingsMetric label="账本账户" value={overview.summary.active_account_count} />
          <SettingsMetric label="活跃会话" value={overview.summary.active_session_count} />
          <SettingsMetric label="运行事项" value={overview.summary.system_issue_count} />
          <SettingsMetric label="连接入口" value="已统一" />
        </div>
      </SettingsSection>

      <SettingsSection
        description="优先处理会影响真实交易、账户边界和运行可靠性的事项。"
        title="安全动作"
      >
        <ActionList
          emptyActionItems={[
            { href: "/settings/connections", label: "查看连接管理" },
            { href: "/settings/security", label: "复查账户安全", variant: "outline" },
          ]}
          emptyActionsLabel="设置待办巡检路径"
          emptyDescription="账户安全、连接管理和系统运行暂无必须立即处理的事项。"
          emptyTitle="暂无设置待办"
          items={buildSettingsActionItems(overview)}
        />
      </SettingsSection>

      <SettingsSection
        description="把账户访问、连接入口和运行保障放在同一张矩阵里，先判断配置风险来自哪个管理域。"
        title="配置状态矩阵"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>管理域</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>关键对象</TableHead>
              <TableHead>说明</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <StatusRow
              description={`${overview.user.email} · ${overview.user.role_names.join("、") || "未分配角色"}`}
              domain="账户安全"
              status={overview.user.is_active ? "账号正常" : "账号停用"}
              tone={overview.user.is_active ? "ok" : "failed"}
              value={overview.user.display_name}
            />
            <StatusRow
              description={
                primaryAccount
                  ? `${primaryAccount.portfolio_name} · ${accountTypeText(primaryAccount.account_type)}`
                  : "尚未建立账本账户"
              }
              domain="账本账户"
              status={overview.accounts.length > 0 ? "已配置" : "未配置"}
              tone={overview.accounts.length > 0 ? "ok" : "neutral"}
              value={primaryAccount?.name ?? "暂无账户"}
            />
            <StatusRow
              description="外部数据源沿用数据管理事实；知识、AI 与工具连接等待公共 Connection 契约。"
              domain="连接管理"
              status="入口可用"
              tone="neutral"
              value="设置 / 连接管理"
            />
            <StatusRow
              description={
                overview.summary.active_session_count > 0
                  ? "当前账号存在可用登录会话"
                  : "当前账号暂无活跃会话"
              }
              domain="登录会话"
              status={overview.summary.active_session_count > 0 ? "正常" : "无活跃会话"}
              tone={overview.summary.active_session_count > 0 ? "ok" : "neutral"}
              value={`${overview.summary.active_session_count} 个活跃会话`}
            />
            <StatusRow
              description={
                overview.system_status.quant_runtime.status !== "ok"
                  ? overview.system_status.quant_runtime.message
                  : overview.system_status.strategy_health_alerting.status !== "ok"
                    ? overview.system_status.strategy_health_alerting.message
                  : overview.system_status.backups.message
              }
              domain="系统运行"
              status={hasSystemIssues ? "需要关注" : "正常"}
              tone={hasSystemIssues ? "degraded" : "ok"}
              value={`${overview.summary.system_issue_count} 个运行事项`}
            />
          </TableBody>
        </Table>
      </SettingsSection>

      <SettingsSection title="系统组件">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
          <ComponentStatus label="数据保存" value={overview.system_status.database} />
          <ComponentStatus label="备份保护" value={overview.system_status.backups} />
          <ComponentStatus label="服务可用性" value={overview.system_status.deployment} />
          <ComponentStatus
            label="旧策略告警"
            value={overview.system_status.strategy_health_alerting}
          />
          <ComponentStatus label="量化运行时" value={overview.system_status.quant_runtime} />
        </div>
      </SettingsSection>
    </>
  );
}

function StatusRow({
  description,
  domain,
  status,
  tone,
  value,
}: {
  description: string;
  domain: string;
  status: string;
  tone: ComponentProps<typeof StatusPill>["tone"];
  value: string;
}) {
  return (
    <TableRow>
      <TableCell className="font-medium text-foreground">{domain}</TableCell>
      <TableCell>
        <StatusPill tone={tone}>{status}</StatusPill>
      </TableCell>
      <TableCell>{value}</TableCell>
      <TableCell className="text-muted-foreground">{description}</TableCell>
    </TableRow>
  );
}

function ComponentStatus({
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
