import { FactorCorrelationWorkspace } from "@/features/factors/factor-correlation-workspace";

export const metadata = { title: "因子相关性" };

export default async function FactorCorrelationsPage({ searchParams }: {
  searchParams: Promise<{ definition?: string | string[] }>;
}) {
  const { definition } = await searchParams;
  const initialFactor = typeof definition === "string" && /^[a-z][a-z0-9_]{0,99}$/.test(definition)
    ? definition : undefined;
  return <FactorCorrelationWorkspace initialFactor={initialFactor} />;
}
