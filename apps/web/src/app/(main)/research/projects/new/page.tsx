import { ResearchProjectsWorkspace } from "@/features/research/research-projects-workspace";
import { isStrategyWatchCode } from "@/features/strategies/strategy-board-config";

export const metadata = { title: "新建研究项目" };

export default async function NewResearchProjectPage({ searchParams }: {
  searchParams: Promise<{ strategy?: string; instrument?: string }>;
}) {
  const { strategy, instrument } = await searchParams;
  const origin = typeof strategy === "string" && isStrategyWatchCode(strategy)
    && typeof instrument === "string" && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(instrument)
    ? { strategy, instrument_id: instrument } : undefined;
  return <ResearchProjectsWorkspace mode="create" origin={origin} />;
}
