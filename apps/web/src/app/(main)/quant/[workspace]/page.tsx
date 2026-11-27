import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { ModelExperimentsWorkspace } from "@/features/model-experiments/model-experiments-workspace";

export const generateMetadata = workspaceMetadata("quant");

export default async function QuantWorkspacePage({ params }: { params: Promise<{ workspace: string }> }) {
  const { workspace } = await params;
  if (!foundationModuleDefinitions.quant.workspaces.some((item) => item.value === workspace)) notFound();
  if (workspace === "experiments") return <ModelExperimentsWorkspace />;
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="quant" />;
}
