import { notFound } from "next/navigation";

import { foundationModuleDefinitions, workspaceMetadata } from "@/components/layout/foundation-modules";
import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";
import { DecisionOutcomesWorkspace } from "@/features/review/decision-outcomes-workspace";

export const generateMetadata = workspaceMetadata("reviews");

export default async function ReviewWorkspacePage({
  params, searchParams,
}: {
  params: Promise<{ workspace: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ workspace }, { portfolio, account, decision, outcome }] = await Promise.all([params, searchParams]);
  if (!foundationModuleDefinitions.reviews.workspaces.some((item) => item.value === workspace)) {
    notFound();
  }

  if (workspace === "decisions") {
    return <DecisionOutcomesWorkspace initial={{
      portfolio: typeof portfolio === "string" ? portfolio : undefined,
      account: typeof account === "string" ? account : undefined,
      decision: typeof decision === "string" ? decision : undefined,
      outcome: typeof outcome === "string" ? outcome : undefined,
    }} />;
  }
  return <ModuleFoundationWorkspace activeWorkspace={workspace} moduleKey="reviews" />;
}
