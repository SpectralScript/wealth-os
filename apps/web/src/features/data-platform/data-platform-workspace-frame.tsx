import type { ReactNode } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";

export function DataPlatformWorkspaceFrame({
  actions,
  children,
  description,
  title,
}: {
  actions?: ReactNode;
  children: ReactNode;
  description?: string;
  title: string;
}) {
  return (
    <PageStack>
      <PageIntroCard
        actions={actions}
        description={description}
        testId="data-platform-workspace"
        title={title}
      />
      {children}
    </PageStack>
  );
}
