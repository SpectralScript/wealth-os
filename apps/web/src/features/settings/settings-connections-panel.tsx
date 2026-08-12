import Link from "next/link";
import { BookOpen, Database, PlugZap } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";

import { SettingsSection } from "./settings-workspace-frame";

export function SettingsConnectionsPanel() {
  return (
    <>
      <Alert>
        <PlugZap />
        <AlertTitle>连接入口已统一到设置</AlertTitle>
        <AlertDescription>
          当前只开放已经存在的数据源管理能力。通用 Connection 契约、授权范围、健康检查和同步诊断将在后续连接切片实现。
        </AlertDescription>
      </Alert>

      <SettingsSection
        description="连接中心负责授权与健康边界；数据管理继续负责 Source 业务配置，两者不混用。"
        title="连接管理"
      >
        <div className="grid gap-4 lg:grid-cols-3">
          <ConnectionCard
            action={
              <Button asChild size="sm" variant="outline">
                <Link href="/data/sources">管理外部数据源</Link>
              </Button>
            }
            description="进入数据管理维护供应商、Source 配置和数据质量，不在设置中复制数据事实。"
            icon={Database}
            status={<StatusPill tone="ok">已有能力</StatusPill>}
            title="外部数据源"
          />
          <ConnectionCard
            description="后续提供只读引用、链接校验和失效提示，不接管知识库正文。"
            icon={BookOpen}
            status={<StatusPill tone="neutral">后续接入</StatusPill>}
            title="Zotero 与 Obsidian"
          />
          <ConnectionCard
            description="后续按最小权限声明能力、范围、数据方向和撤回方式，不复用旧券商连接。"
            icon={PlugZap}
            status={<StatusPill tone="neutral">后续接入</StatusPill>}
            title="AI 与工具连接"
          />
        </div>
      </SettingsSection>

      <SettingsSection title="授权边界">
        <ul className="grid gap-3 text-sm text-muted-foreground md:grid-cols-2">
          <li className="rounded-lg border p-4">只展示授权元数据，不回显 token、secret 或本地敏感路径。</li>
          <li className="rounded-lg border p-4">连接、Source 与外部事实分别归属，不因入口统一而合并事实所有权。</li>
          <li className="rounded-lg border p-4">新增、重新授权、暂停和删除必须明确影响范围与恢复方式。</li>
          <li className="rounded-lg border p-4">同步运行由未来 Task/ProgramRun 承接，不把连接状态当作任务状态。</li>
        </ul>
      </SettingsSection>
    </>
  );
}

function ConnectionCard({
  action,
  description,
  icon: Icon,
  status,
  title,
}: {
  action?: React.ReactNode;
  description: string;
  icon: typeof Database;
  status: React.ReactNode;
  title: string;
}) {
  return (
    <Card className="h-full">
      <CardHeader className="space-y-3">
        <div className="flex items-start justify-between gap-3">
          <Icon className="size-5 text-primary" />
          {status}
        </div>
        <CardTitle className="text-base">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      {action ? <CardContent>{action}</CardContent> : null}
    </Card>
  );
}
