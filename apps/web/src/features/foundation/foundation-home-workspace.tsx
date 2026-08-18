import {
  ArrowRight,
  BellRing,
  BookOpenCheck,
  BriefcaseBusiness,
  ClipboardCheck,
  Database,
  FlaskConical,
  Home,
  ListTodo,
  Search,
  Settings,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";

const moduleDirectory = [
  { key: "home", title: "工作台", href: "/home", description: "统一入口，查看业务状态、待办与最近工作。", icon: Home },
  { key: "data", title: "数据管理", href: "/data/assets", description: "准备、检查、冻结、读取和恢复可信投资数据。", icon: Database },
  { ...foundationModuleDefinitions.research, href: "/research/projects", icon: Search },
  { ...foundationModuleDefinitions.quant, href: "/quant/projects", icon: FlaskConical },
  { ...foundationModuleDefinitions.portfolio, href: "/portfolio/accounts", icon: BriefcaseBusiness },
  { ...foundationModuleDefinitions.risk, href: "/risk/issues", icon: ShieldCheck },
  { ...foundationModuleDefinitions.decisions, href: "/decisions/proposals", icon: ClipboardCheck },
  { ...foundationModuleDefinitions.reviews, href: "/reviews/decisions", icon: BookOpenCheck },
  { ...foundationModuleDefinitions.tasks, href: "/tasks/attention", icon: ListTodo },
  { ...foundationModuleDefinitions.settings, href: "/settings/onboarding", icon: Settings },
] as const;

const investmentManagementCycle = [
  { href: "/data/assets", label: "可信数据" },
  { href: "/research/evidence", label: "研究证据" },
  { href: "/quant/projects", label: "量化分析" },
  { href: "/portfolio/positions", label: "组合与风险" },
  { href: "/decisions/proposals", label: "人工决策" },
  { href: "/decisions/external-facts", label: "外部事实与对账" },
  { href: "/reviews/decisions", label: "复盘与改进" },
] as const;

export function FoundationHomeWorkspace() {
  return (
    <PageStack>
      <header className="flex flex-col gap-5 border-b border-border pb-6 lg:flex-row lg:items-end lg:justify-between">
        <div className="max-w-3xl">
          <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">工作台</h1>
          <p className="mt-3 max-w-2xl text-sm leading-6 text-muted-foreground sm:text-base">
            从可信数据到人工决策，在一套可追溯的工作流中完成投资研究与管理。
          </p>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Button asChild><Link href="/settings/onboarding">开始首次设置</Link></Button>
          <Button asChild variant="outline"><Link href="#investment-cycle">查看投资闭环</Link></Button>
        </div>
      </header>

      <section className="flex flex-col gap-3" id="investment-cycle">
        <div>
          <h2 className="text-lg font-semibold">投资管理闭环</h2>
          <p className="text-sm text-muted-foreground">
            这里呈现真实业务对象的衔接关系；工程开发阶段不会作为投资流程或产品状态展示。
          </p>
        </div>
        <div className="grid gap-2 md:grid-cols-4 xl:grid-cols-7">
          {investmentManagementCycle.map((step, index) => (
            <Link
              className="group relative min-w-0 border border-border bg-card px-4 py-4 transition-colors hover:border-primary/40 hover:bg-primary/[0.02]"
              href={step.href}
              key={step.href}
            >
              <p className="text-xs text-muted-foreground">业务环节 {index + 1}</p>
              <p className="mt-1 text-sm font-semibold">{step.label}</p>
              {index < investmentManagementCycle.length - 1 ? (
                <ArrowRight className="absolute -right-2.5 top-1/2 z-10 hidden size-5 -translate-y-1/2 bg-background p-1 text-muted-foreground xl:block" />
              ) : null}
            </Link>
          ))}
        </div>
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(18rem,0.38fr)]">
        <Card>
          <CardHeader>
            <CardTitle>当前模块</CardTitle>
            <CardDescription>页面框架与真实业务状态分开表达，不用占位数据冒充投资事实。</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <div className="divide-y divide-border">
              {moduleDirectory.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    className="group grid gap-2 px-4 py-3.5 transition-colors hover:bg-muted/40 sm:grid-cols-[minmax(9rem,0.3fr)_minmax(0,1fr)_auto] sm:items-center sm:gap-4 sm:px-6"
                    href={item.href}
                    key={item.key}
                  >
                    <div className="flex items-center gap-3">
                      <Icon className="size-4 text-muted-foreground" />
                      <span className="text-sm font-medium">{item.title}</span>
                    </div>
                    <p className="text-sm text-muted-foreground">{item.description}</p>
                    <div className="flex items-center gap-3">
                      <StatusPill tone="ok">框架就绪</StatusPill>
                      <ArrowRight className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary" />
                    </div>
                  </Link>
                );
              })}
            </div>
          </CardContent>
        </Card>

        <div className="grid gap-4">
          <Card>
            <CardHeader>
              <CardTitle>需要我处理</CardTitle>
              <CardDescription>未来只汇总各模块的权威事件。</CardDescription>
            </CardHeader>
            <CardContent>
              <EmptyState title="暂无待处理事项">
                Task 将来自审批、异常、质量问题、复核和到期事件，不由工作台自行创建状态。
              </EmptyState>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>最近工作</CardTitle>
              <CardDescription>按 canonical 对象记录最近访问与处理。</CardDescription>
            </CardHeader>
            <CardContent>
              <EmptyState title="暂无最近工作记录">
                开始访问模块后，这里将提供返回原对象的恢复入口。
              </EmptyState>
            </CardContent>
          </Card>
        </div>
      </div>

      <Alert>
        <BellRing />
        <AlertTitle>产品边界说明</AlertTitle>
        <AlertDescription>
          WealthOS 仅提供投资研究与管理工具，不提供券商登录，不进行自动交易。AI 助手受控运行，不能修改确定性事实与原始数据。
        </AlertDescription>
      </Alert>
    </PageStack>
  );
}
