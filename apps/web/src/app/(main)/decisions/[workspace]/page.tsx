import { notFound } from "next/navigation";

import { foundationModuleDefinitions } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";

export default async function DecisionsWorkspacePage({ params }: { params: Promise<{ workspace: string }> }) {
  const { workspace } = await params;
  if (!foundationModuleDefinitions.decisions.workspaces.some((item) => item.value === workspace)) notFound();
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="decisions" />;
}
