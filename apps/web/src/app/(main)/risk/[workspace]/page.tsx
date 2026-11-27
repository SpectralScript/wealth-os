import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { PortfolioRiskWorkspace } from "@/features/risk/portfolio-risk-workspace";

export const generateMetadata = workspaceMetadata("risk");

export default async function RiskWorkspacePage({ params, searchParams }: {
  params: Promise<{ workspace: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ workspace }, { portfolio, account, valuation, assessment }] = await Promise.all([params, searchParams]);
  if (!foundationModuleDefinitions.risk.workspaces.some((item) => item.value === workspace)) notFound();
  if (workspace === "exposures" || workspace === "exceptions") {
    return <PortfolioRiskWorkspace mode={workspace} initial={{
      portfolio: typeof portfolio === "string" ? portfolio : undefined,
      account: typeof account === "string" ? account : undefined,
      valuation: typeof valuation === "string" ? valuation : undefined,
      assessment: typeof assessment === "string" ? assessment : undefined,
    }} />;
  }
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="risk" />;
}
