import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { RunTasksWorkspace } from "@/features/run-tasks/run-tasks-workspace";

export const generateMetadata = workspaceMetadata("tasks");

export default async function TasksWorkspacePage({
  params,
}: {
  params: Promise<{ workspace: string }>;
}) {
  const { workspace } = await params;
  if (
    !foundationModuleDefinitions.tasks.workspaces.some(
      (item) => item.value === workspace,
    )
  )
    notFound();
  if (workspace === "attention" || workspace === "notifications" || workspace === "search") {
    return <RunTasksWorkspace workspace={workspace} />;
  }
  return (
    <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="tasks" />
  );
}
