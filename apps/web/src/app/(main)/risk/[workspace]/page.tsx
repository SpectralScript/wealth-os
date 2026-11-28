import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { PortfolioAdmissionWorkspace } from "@/features/risk/portfolio-admission-workspace";
import { PortfolioRiskWorkspace } from "@/features/risk/portfolio-risk-workspace";

export const generateMetadata = workspaceMetadata("risk");

export default async function RiskWorkspacePage({ params, searchParams }: {
  params: Promise<{ workspace: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ workspace }, { portfolio, account, valuation, assessment }] = await Promise.all([params, searchParams]);
  if (!foundationModuleDefinitions.risk.workspaces.some((item) => item.value === workspace)) notFound();
  if (workspace === "simulations") {
    const base = typeof portfolio === "string" && typeof account === "string" && typeof valuation === "string"
      ? { portfolio_id: portfolio, account_id: account, valuation_id: valuation } : undefined;
    return <PortfolioAdmissionWorkspace base={base} />;
  }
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
