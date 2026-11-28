import { FinancialObjectsWorkspace } from "@/features/market/financial-objects-workspace";

export const metadata = { title: "证券对象" };

export default async function FinancialObjectsPage({ searchParams }: {
  searchParams: Promise<{ q?: string | string[] }>;
}) {
  const { q } = await searchParams;
  return <FinancialObjectsWorkspace initialSearch={typeof q === "string" ? q : ""} />;
}
