import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { PageHeader } from "@/components/layout/page-header";
import { CardGrid, PageStack } from "@/components/layout/page-layout";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

import { boardPath, boards, strategyCodes } from "./strategy-board-config";
import { strategyDisplayCode } from "./strategy-display";
import { familyLabels } from "./strategy-evidence-labels";
import { factorValidationLink, strategyBacktestPath } from "./strategy-workflow-links";

const routeLink = { href: "/quant/routing", label: "策略路由", variant: "outline" as const };

export function StrategyBoardDirectory() {
  return <PageStack>
    <PageHeader title="策略看板"
      description="跟踪标的、信号和指标，发现机会后结合公司和行业证据开展研究。"
      actionItems={[{ href: "/research/daily", label: "查看研究机会" }, routeLink, factorValidationLink,
        { href: strategyBacktestPath, label: "纯量化回测", variant: "outline" }]} />
    <CardGrid className="lg:grid-cols-2 min-[1400px]:grid-cols-3">
      {Object.entries(familyLabels).map(([family, label]) => (
        <Card key={family} id={family} className="scroll-mt-24">
          <CardHeader className="min-h-[3.75rem] justify-center border-b bg-muted/35 pb-3">
            <CardTitle asChild><h2>{label}</h2></CardTitle>
          </CardHeader>
          <CardContent className="px-3 py-2">
            <ul className="divide-y">
              {strategyCodes.filter((code) => boards[code].family === family).map((code) => (
                <li key={code}>
                  <Link className="group grid min-h-[5.375rem] grid-cols-[3.5rem_minmax(0,1fr)_1rem] items-start gap-2.5 rounded-md px-2.5 py-3 transition-colors hover:bg-accent focus-visible:outline-2 focus-visible:outline-ring"
                    href={boardPath(code)}>
                    <span className="mt-0.5 w-fit whitespace-nowrap rounded bg-primary/[0.08] px-1.5 py-0.5 text-xs font-semibold tabular-nums text-primary">{strategyDisplayCode(code)}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-semibold">{boards[code].title}</span>
                      <span className="mt-0.5 block text-xs leading-5 text-muted-foreground">{boards[code].purpose}</span>
                    </span>
                    <ArrowRight aria-hidden className="mt-0.5 size-4 text-muted-foreground group-hover:text-primary" />
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ))}
    </CardGrid>
  </PageStack>;
}
