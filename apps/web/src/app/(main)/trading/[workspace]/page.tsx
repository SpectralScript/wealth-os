import { notFound } from "next/navigation";

import TradingPage from "../page";

const remainingTradingWorkspaces = new Set(["overview", "positions", "rebalance", "risk"]);

export default async function TradingWorkspacePage({
  params,
}: {
  params: Promise<{ workspace: string }>;
}) {
  const { workspace } = await params;
  if (!remainingTradingWorkspaces.has(workspace)) {
    notFound();
  }

  return <TradingPage />;
}
