import { notFound } from "next/navigation";

import { StrategyBoard } from "@/features/strategies/strategy-boards";
import { isStrategyWatchCode, strategyLabel } from "@/features/strategies/strategy-board-config";

export async function generateMetadata({ params }: { params: Promise<{ strategy: string }> }) {
  const { strategy } = await params;
  return { title: isStrategyWatchCode(strategy) ? strategyLabel(strategy) : "策略跟踪" };
}

export default async function StrategyBoardPage({ params, searchParams }: {
  params: Promise<{ strategy: string }>;
  searchParams: Promise<{ recovery?: string | string[] }>;
}) {
  const { strategy } = await params;
  if (!isStrategyWatchCode(strategy)) notFound();
  const { recovery } = await searchParams;
  return <StrategyBoard strategy={strategy} recoveryTarget={typeof recovery === "string" ? recovery : undefined} />;
}
