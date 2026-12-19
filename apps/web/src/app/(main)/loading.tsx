"use client";

import { usePathname } from "next/navigation";

import { getWorkbenchLocation } from "@/components/layout/workbench-navigation";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { LoadingState } from "@/components/ui/feedback-state";

export default function WorkspaceLoading() {
  const { current } = getWorkbenchLocation(usePathname());
  return (
    <WorkspacePage title={current}>
      <LoadingState>正在打开工作区…</LoadingState>
    </WorkspacePage>
  );
}
