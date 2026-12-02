import { ArrowRight, ChartCandlestick, Database, FlaskConical, Landmark, ListTodo, NotebookPen, ShieldCheck, Workflow } from "lucide-react";
import Link from "next/link";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { PageHeader } from "@/components/layout/page-header";
import { CardGrid, PageStack } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { strategyBacktestPath, strategyBoardPath } from "@/features/strategies/strategy-workflow-links";

const work = [
  {
    title: "观察市场",
    description: "核对收盘状态、行业主线与关注标的。",
    href: marketWorkspaces.overview.href,
    label: marketWorkspaces.overview.label,
    icon: ChartCandlestick,
    related: marketWorkspaces.instruments,
  },
  {
    title: "策略研究与回测",
    description: "在策略看板查看信号，也可对规则明确的策略运行纯量化回测。",
    href: strategyBoardPath,
    label: "策略看板",
    icon: FlaskConical,
    related: { href: "/research/projects", label: "研究项目" },
    alternative: { href: strategyBacktestPath, label: "纯量化回测" },
  },
  {
    title: "录入券商流水",
    description: "登记券商 App 的成交、分红、费用和出入金。",
    href: "/decisions/external-facts",
    label: "券商流水",
    icon: Landmark,
    related: { href: "/decisions/reconciliation", label: "账单核对" },
  },
  {
    title: "核对持仓与复盘",
    description: "检查实际持仓和共同风险，回看决策依据与结果。",
    href: "/portfolio/positions",
    label: "真实持仓",
    icon: NotebookPen,
    related: { href: "/reviews/decisions", label: "决策复盘" },
  },
];

const maintenance = [
  { href: "/risk/exposures", label: "风险暴露与情景", icon: ShieldCheck },
  { href: "/data/assets", label: "标准数据", icon: Database },
  { href: "/tasks/attention", label: "查看任务待办", icon: ListTodo },
  { href: "/tasks/overview", label: "运行概览", icon: Workflow },
];

export function FoundationHomeWorkspace() {
  return (
    <PageStack>
      <PageHeader title="工作台" surface="feature" description="观察市场、验证策略、核对券商流水与复盘决策。"
        actions={<Button asChild><Link href="/research/daily">打开日常研究<ArrowRight data-icon="inline-end" /></Link></Button>} />

      <section aria-labelledby="daily-work" className="flex scroll-mt-24 flex-col gap-3" id="investment-workflow">
        <h2 className="text-base font-semibold tracking-tight" id="daily-work">日常投资工作</h2>
        <CardGrid className="sm:grid-cols-2">
          {work.map(({ title, description, href, label, icon: Icon, related, alternative }) => (
            <Card key={href}>
              <CardHeader className="flex-row items-center gap-3">
                <span className="grid size-10 shrink-0 place-items-center rounded-lg bg-primary/10 text-primary">
                  <Icon aria-hidden className="size-5" />
                </span>
                <CardTitle asChild><h3>{title}</h3></CardTitle>
              </CardHeader>
              <CardContent>
                <CardDescription>{description}</CardDescription>
              </CardContent>
              <CardFooter className="border-t pt-3">
                <Button asChild size="sm" variant="secondary" className="text-primary">
                  <Link href={href}>{label}<ArrowRight data-icon="inline-end" /></Link>
                </Button>
                {alternative ? <Button asChild size="sm" variant="ghost"><Link href={alternative.href}>{alternative.label}</Link></Button> : null}
                <Button asChild size="sm" variant="ghost"><Link href={related.href}>{related.label}</Link></Button>
              </CardFooter>
            </Card>
          ))}
        </CardGrid>
      </section>

      <section aria-labelledby="maintenance" className="flex flex-col gap-3">
        <h2 className="text-base font-semibold tracking-tight" id="maintenance">核验与维护</h2>
        <Card variant="flat" density="compact">
          <CardContent className="grid grid-cols-2 gap-1.5 xl:grid-cols-4">
            {maintenance.map(({ href, label, icon: Icon }) => <Button asChild key={href} variant="ghost"
              className="h-auto min-h-11 justify-start whitespace-normal px-2 text-left sm:px-3">
              <Link href={href}><Icon aria-hidden="true" className="text-muted-foreground" /><span className="min-w-0">{label}</span></Link>
            </Button>)}
          </CardContent>
        </Card>
      </section>
    </PageStack>
  );
}
