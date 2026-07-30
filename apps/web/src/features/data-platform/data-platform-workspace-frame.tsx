"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

const workspaceItems = [
  { href: "/data/assets", label: "数据资产" },
  { href: "/data/sources", label: "数据来源" },
  { href: "/data/automations", label: "自动化" },
  { href: "/data/runs", label: "运行" },
  { href: "/data/quality", label: "质量" },
  { href: "/data/snapshots", label: "版本发布" },
  { href: "/data/access", label: "查询与接入" },
] as const;

export function DataPlatformWorkspaceFrame({
  actions,
  children,
  description,
  title,
}: {
  actions?: ReactNode;
  children: ReactNode;
  description: string;
  title: string;
}) {
  const pathname = usePathname();

  return (
    <PageStack>
      <PageIntroCard
        actions={actions}
        aside={<Badge variant="secondary">权威数据平台</Badge>}
        description={description}
        testId="data-platform-workspace"
        title={title}
      />
      <nav
        aria-label="数据平台工作区"
        className="flex min-w-0 gap-2 overflow-x-auto pb-1"
      >
        {workspaceItems.map((item) => {
          const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
          return (
            <Button asChild key={item.href} size="sm" variant={active ? "default" : "outline"}>
              <Link aria-current={active ? "page" : undefined} href={item.href}>
                {item.label}
              </Link>
            </Button>
          );
        })}
      </nav>
      <Alert>
        <AlertDescription>
          所有工作区共享同一数据资产契约、Snapshot、Release、Lineage 与查询证据。
        </AlertDescription>
      </Alert>
      {children}
    </PageStack>
  );
}
