import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { AdjustmentProposalsWorkspace } from "@/features/decisions/adjustment-proposals-workspace";
import { ExternalFactsWorkspace } from "@/features/decisions/external-facts-workspace";
import { InvestmentDecisionsWorkspace } from "@/features/decisions/investment-decisions-workspace";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";

export const generateMetadata = workspaceMetadata("decisions");

export default async function DecisionsWorkspacePage({ params, searchParams }: {
  params: Promise<{ workspace: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ workspace }, { portfolio, account, batch, risk, proposal, decision, opportunity, market, symbol }] = await Promise.all([params, searchParams]);
  if (!foundationModuleDefinitions.decisions.workspaces.some((item) => item.value === workspace)) notFound();
  if (workspace === "proposals") {
    return <AdjustmentProposalsWorkspace initial={{
      portfolio: typeof portfolio === "string" ? portfolio : undefined,
      account: typeof account === "string" ? account : undefined,
      risk: typeof risk === "string" ? risk : undefined,
      proposal: typeof proposal === "string" ? proposal : undefined,
    }} />;
  }
  if (workspace === "records") {
    return <InvestmentDecisionsWorkspace initial={{
      portfolio: typeof portfolio === "string" ? portfolio : undefined,
      account: typeof account === "string" ? account : undefined,
      proposal: typeof proposal === "string" ? proposal : undefined,
      opportunity: typeof opportunity === "string" && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(opportunity) ? opportunity : undefined,
      decision: typeof decision === "string" ? decision : undefined,
    }} />;
  }
  if (workspace === "external-facts" || workspace === "reconciliation") {
    return <ExternalFactsWorkspace
      prefill={typeof market === "string" && typeof symbol === "string" ? { market: market.slice(0, 80), symbol: symbol.slice(0, 80) } : undefined}
      portfolio={typeof portfolio === "string" ? portfolio : undefined}
      account={typeof account === "string" ? account : undefined}
      batch={typeof batch === "string" ? batch : undefined} />;
  }
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="decisions" />;
}
