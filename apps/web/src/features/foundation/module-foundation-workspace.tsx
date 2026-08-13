import { ArrowRight, CheckCircle2, CircleDashed, Route } from "lucide-react";
import Link from "next/link";

import {
  getFoundationModuleDefinition,
  type FoundationModuleDefinition,
  type FoundationModuleKey,
} from "@/components/layout/foundation-modules";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { Separator } from "@/components/ui/separator";
import { StatusPill } from "@/components/ui/status-pill";

export function ModuleFoundationWorkspace({
  activeWorkspace,
  moduleKey,
}: {
  activeWorkspace?: string;
  moduleKey: FoundationModuleKey;
}) {
  const definition = getFoundationModuleDefinition(moduleKey);
  const active = definition.workspaces.find((workspace) => workspace.value === activeWorkspace);

  return (
    <PageStack>
      <header className="flex flex-col gap-5 border-b border-border pb-6 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-3xl">
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
            {active?.label ?? definition.title}
          </h1>
          <p className="mt-3 text-sm leading-6 text-muted-foreground sm:text-base">
            {active?.description ?? definition.description}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <StatusPill tone="ok">页面框架已就绪</StatusPill>
        </div>
      </header>

      <WorkspaceNavigation activeWorkspace={activeWorkspace} definition={definition} />

      {active ? (
        <Card>
          <CardHeader>
            <CardTitle>{active.label}工作区</CardTitle>
            <CardDescription>
              路由、布局、空态、恢复入口和模块边界已经建立；真实数据和动作将在对应功能实现后接入。
            </CardDescription>
          </CardHeader>
          <CardContent>
            <EmptyState
              actionItems={[
                { href: definition.href, label: `返回${definition.title}` },
                { href: "/home#investment-cycle", label: "查看投资闭环", variant: "outline" },
              ]}
              title="等待业务能力接入"
            >
              这里不会展示前端虚构数据。后续应接入权威 API、完整状态语义、权限与恢复动作。
            </EmptyState>
          </CardContent>
        </Card>
      ) : (
        <FoundationReadiness definition={definition} />
      )}

      <Alert>
        <Route />
        <AlertTitle>模块边界</AlertTitle>
        <AlertDescription>{definition.boundary}</AlertDescription>
      </Alert>
    </PageStack>
  );
}

function WorkspaceNavigation({
  activeWorkspace,
  definition,
}: {
  activeWorkspace?: string;
  definition: FoundationModuleDefinition;
}) {
  return (
    <section aria-labelledby={`${definition.key}-workspace-title`} className="flex flex-col gap-3">
      <div>
        <h2 className="text-lg font-semibold" id={`${definition.key}-workspace-title`}>页面目录</h2>
        <p className="text-sm text-muted-foreground">canonical 路由可以直接刷新，并为后续领域组件保留稳定挂载点。</p>
      </div>
      <Card>
        <CardContent className="p-0">
          <div className="divide-y divide-border">
            {definition.workspaces.map((workspace) => {
              const selected = workspace.value === activeWorkspace;
              return (
                <Link
                  aria-current={selected ? "page" : undefined}
                  className="group grid gap-2 px-4 py-4 transition-colors hover:bg-muted/40 sm:grid-cols-[minmax(9rem,0.35fr)_minmax(0,1fr)_auto] sm:items-center sm:gap-4 sm:px-5"
                  href={workspace.href}
                  key={workspace.value}
                >
                  <div className="flex items-center gap-3">
                    {selected ? <CheckCircle2 className="size-4 text-primary" /> : <CircleDashed className="size-4 text-muted-foreground" />}
                    <span className="text-sm font-medium">{workspace.label}</span>
                  </div>
                  <p className="text-sm text-muted-foreground">{workspace.description}</p>
                  <ArrowRight className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary" />
                </Link>
              );
            })}
          </div>
        </CardContent>
      </Card>
    </section>
  );
}

function FoundationReadiness({ definition }: { definition: FoundationModuleDefinition }) {
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(18rem,0.42fr)]">
      <Card>
        <CardHeader>
          <CardTitle>接入约定</CardTitle>
          <CardDescription>后续功能应沿稳定边界纵向替换，不再建立第二套导航或临时中心。</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <ReadinessRow title="路由与布局" detail="一级入口、工作区深链、桌面和窄屏容器已经统一。" />
          <Separator />
          <ReadinessRow title="状态与恢复" detail="页面保留 loading、empty、ready、blocked、failed 和 recovery 的接入位置。" />
          <Separator />
          <ReadinessRow title="领域能力" detail="由对应模块的 API、权限、测试和发布任务提供，不在框架层模拟。" />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>下一步</CardTitle>
          <CardDescription>从第一个工作区开始接入真实对象。</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <Button asChild>
            <Link href={definition.workspaces[0].href}>进入{definition.workspaces[0].label}<ArrowRight /></Link>
          </Button>
          <Button asChild variant="outline">
            <Link href="/home#investment-cycle">查看投资闭环</Link>
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}

function ReadinessRow({ detail, title }: { detail: string; title: string }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-4">
      <p className="text-sm font-medium">{title}</p>
      <p className="text-sm leading-6 text-muted-foreground">{detail}</p>
    </div>
  );
}
