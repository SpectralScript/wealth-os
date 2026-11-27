import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { PortfolioBaseline } from "@/features/portfolio/portfolio-baseline";
import { PortfolioValuationWorkspace } from "@/features/portfolio/portfolio-valuation-workspace";

export const generateMetadata = workspaceMetadata("portfolio");

export default async function PortfolioWorkspacePage({ params, searchParams }: {
  params: Promise<{ workspace: string }>;
  searchParams: Promise<{ portfolio?: string | string[]; account?: string | string[]; version?: string | string[]; valuation?: string | string[] }>;
}) {
  const [{ workspace }, { portfolio, account, version, valuation }] = await Promise.all([params, searchParams]);
  if (!foundationModuleDefinitions.portfolio.workspaces.some((item) => item.value === workspace)) notFound();
  if (workspace === "accounts" || workspace === "positions") {
    return <PortfolioBaseline mode={workspace}
      initialPortfolio={typeof portfolio === "string" ? portfolio : undefined}
      initialAccount={typeof account === "string" ? account : undefined}
      initialVersion={typeof version === "string" && /^[1-9][0-9]{0,8}$/.test(version) ? Number(version) : undefined} />;
  }
  if (workspace === "performance") {
    return <PortfolioValuationWorkspace initial={{
      portfolio: typeof portfolio === "string" ? portfolio : undefined,
      account: typeof account === "string" ? account : undefined,
      valuation: typeof valuation === "string" ? valuation : undefined,
    }} />;
  }
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="portfolio" />;
}
