import { notFound } from "next/navigation";

import { StrategyBoards } from "@/features/strategies/strategy-boards";
import { isStrategyWatchCode } from "@/features/strategies/strategy-board-config";

export const metadata = { title: "策略跟踪" };

export default async function StrategyBoardPage({ params }: {
  params: Promise<{ strategy: string }>;
}) {
  const { strategy } = await params;
  if (!isStrategyWatchCode(strategy)) notFound();
  return <StrategyBoards strategy={strategy} />;
}
