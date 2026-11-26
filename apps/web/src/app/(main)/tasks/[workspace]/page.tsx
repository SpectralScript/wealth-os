import { RunsWorkspace } from "@/features/program-runs/runs-workspace";

import { notFound } from "next/navigation";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { RunTasksWorkspace } from "@/features/run-tasks/run-tasks-workspace";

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
  if (workspace === "runs") return <RunsWorkspace />;
  if (workspace === "attention" || workspace === "notifications" || workspace === "search") {
    return <RunTasksWorkspace workspace={workspace} />;
  }
  return (
    <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="tasks" />
  );
}
