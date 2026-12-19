"use client";

import { createContext, useContext, type ComponentProps, type ReactNode } from "react";

import { Card, CardContent } from "@/components/ui/card";
import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";

export const WorkspaceRouteTabs = createContext<ReactNode>(null);

type WorkspacePageProps = Omit<ComponentProps<typeof PageHeader>, "className"> & {
  children?: ReactNode;
  embedded?: boolean;
  navigation?: ReactNode;
  stackClassName?: string;
};

export function WorkspacePage({
  children,
  embedded = false,
  navigation,
  stackClassName,
  ...header
}: WorkspacePageProps) {
  const routeTabs = useContext(WorkspaceRouteTabs);
  return (
    <PageStack className={stackClassName}>
      {!embedded && (
        <>
          <Card variant="flat" density="compact" data-workspace-header="">
            <CardContent><PageHeader {...header} /></CardContent>
          </Card>
          {routeTabs}
        </>
      )}
      {navigation}
      {children}
    </PageStack>
  );
}
