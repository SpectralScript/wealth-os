"use client";

import type { ReactNode } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { Badge } from "@/components/ui/badge";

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
  return (
    <PageStack>
      <PageIntroCard
        actions={actions}
        aside={<Badge variant="secondary">数据管理中心</Badge>}
        description={description}
        testId="data-platform-workspace"
        title={title}
      />
      {children}
    </PageStack>
  );
}
