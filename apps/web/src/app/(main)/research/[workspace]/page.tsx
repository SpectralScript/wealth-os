import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { ResearchProjectsWorkspace } from "@/features/research/research-projects-workspace";

export const generateMetadata = workspaceMetadata("research");

export default async function ResearchWorkspacePage({ params }: { params: Promise<{ workspace: string }> }) {
  const { workspace } = await params;
  if (!foundationModuleDefinitions.research.workspaces.some((item) => item.value === workspace)) notFound();
  if (workspace === "projects") return <ResearchProjectsWorkspace mode="list" />;
  if (workspace === "materials" || workspace === "evidence" || workspace === "hypotheses" || workspace === "events") {
    return <ResearchProjectsWorkspace mode={workspace} />;
  }
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="research" />;
}
