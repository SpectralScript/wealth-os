import type { ReactNode } from "react";

import { WorkspacePage } from "@/components/layout/workspace-page";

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
    <WorkspacePage
      actions={actions}
      description={description}
      testId="data-platform-workspace"
      title={title}
    >
      {children}
    </WorkspacePage>
  );
}
