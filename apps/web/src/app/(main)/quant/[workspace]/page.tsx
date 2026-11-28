import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { ModelExperimentsWorkspace } from "@/features/model-experiments/model-experiments-workspace";
import { StrategyResearchRoutingWorkspace } from "@/features/strategies/strategy-research-routing";

export const generateMetadata = workspaceMetadata("quant");

export default async function QuantWorkspacePage({ params }: { params: Promise<{ workspace: string }> }) {
  const { workspace } = await params;
  if (!foundationModuleDefinitions.quant.workspaces.some((item) => item.value === workspace)) notFound();
  if (workspace === "experiments") return <ModelExperimentsWorkspace />;
  if (workspace === "routing") return <StrategyResearchRoutingWorkspace />;
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="quant" />;
}
