import { StrategyDirectoryWorkspace } from "@/features/strategies/strategy-directory-workspace";

export const metadata = { title: "策略目录与版本" };

export default async function StrategyDirectoryPage({ searchParams }: {
  searchParams: Promise<{ plan?: string | string[]; automation?: string | string[] }>;
}) {
  const { plan, automation } = await searchParams;
  return <StrategyDirectoryWorkspace focusPlan={typeof plan === "string" ? plan : undefined}
    showAutomation={automation === "1"} />;
}
