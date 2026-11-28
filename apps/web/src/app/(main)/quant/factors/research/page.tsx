import { FactorResearchCards } from "@/features/factors/factor-research-cards";

export const metadata = { title: "因子研究卡片" };

export default async function FactorResearchPage({ searchParams }: {
  searchParams: Promise<{ code?: string }>;
}) {
  return <FactorResearchCards initial={((await searchParams).code ?? "")} />;
}
