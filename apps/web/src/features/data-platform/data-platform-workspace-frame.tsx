import type { ReactNode } from "react";

import { PageHeader } from "@/components/layout/page-header";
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
      <PageHeader
        actions={actions}
        description={description}
        testId="data-platform-workspace"
        title={title}
      />
      {children}
    </PageStack>
  );
}
