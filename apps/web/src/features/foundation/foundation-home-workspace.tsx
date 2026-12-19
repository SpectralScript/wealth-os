import { ArrowUpRight, BookOpen, CirclePlay, ChartPie, Wallet, ReceiptText, ChartNoAxesCombined, ShieldCheck, History, ChevronRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { assetPages, decisionPages } from "@/components/layout/account-pages";
import { marketWorkspaces, marketWatchlistPage } from "@/components/layout/main-navigation";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { CardGrid } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";

const shortcuts = [
  { ...assetPages[0], icon: Wallet },
  { ...assetPages[1], icon: ReceiptText },
  { ...assetPages[2], icon: ChartNoAxesCombined },
  { ...assetPages[3], icon: ShieldCheck },
  { ...decisionPages[2], icon: History },
];

export function FoundationHomeWorkspace({
  opportunities,
  plans,
  children,
}: {
  opportunities?: ReactNode;
  plans?: ReactNode;
  children?: ReactNode;
}) {
  const lanes = [
    {
      title: "最近更新的研究机会",
      icon: BookOpen,
      primary: { href: "/research/daily", label: "日常研究" },
      content: opportunities,
      links: [marketWatchlistPage, { href: "/research/projects", label: "研究项目" }],
    },
    {
      title: "实盘计划",
      icon: CirclePlay,
      primary: { href: "/portfolio/resonance?mode=live", label: "实盘跟踪" },
      content: plans,
      links: [
        { href: "/quant/experiments", label: "实验与回测" },
        { href: "/portfolio/resonance?mode=history", label: "历史回放" },
      ],
    },
  ];
  return (
    <WorkspacePage
      title="工作台"
      actionItems={[
        { ...marketWorkspaces.overview, variant: "outline" },
        { href: "/tasks/attention", label: "运行待办", variant: "outline" },
      ]}
    >
      <CardGrid layout="pair" aria-label="研究机会与实盘计划">
        {lanes.map(({ title, primary, content, links, icon: Icon }) => (
          <Card key={title}>
            <CardHeader layout="toolbar">
              <CardTitle asChild className="flex items-center gap-2 sm:text-lg">
                <h2>
                  <Icon aria-hidden className="size-8 rounded-md bg-accent p-1.5 text-primary" />
                  {title}
                </h2>
              </CardTitle>
              <Button asChild size="sm">
                <Link href={primary.href}>
                  {primary.label}
                  <ArrowUpRight aria-hidden />
                </Link>
              </Button>
            </CardHeader>
            <CardContent className="flex-1">{content}</CardContent>
            <CardFooter className="gap-2 rounded-b-lg border-t bg-muted/25 py-2">
              {links.map(({ href, label }) => (
                <Button key={href} asChild variant="outline" size="sm">
                  <Link href={href}>{label}<ChevronRight aria-hidden /></Link>
                </Button>
              ))}
            </CardFooter>
          </Card>
        ))}
      </CardGrid>
      {children}
      <Card>
        <CardHeader>
          <CardTitle asChild className="flex items-center gap-2 sm:text-lg">
            <h2>
              <ChartPie aria-hidden className="size-5 text-primary" />
              账户与决策
            </h2>
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-2 gap-2 xl:grid-cols-5">
          {shortcuts.map(({ href, label, icon: Icon }) => (
            <Button key={href} asChild variant="outline" size="sm" className="h-auto min-h-12 justify-start whitespace-normal gap-2 bg-muted/50 px-3 last:col-span-2 hover:text-primary xl:last:col-span-1">
              <Link href={href}>
                <Icon aria-hidden className="text-primary" />
                {label}
                <ChevronRight aria-hidden className="ml-auto text-muted-foreground" />
              </Link>
            </Button>
          ))}
        </CardContent>
      </Card>
    </WorkspacePage>
  );
}
