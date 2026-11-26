import { FactorDetailWorkspace } from "@/features/factors/factor-detail-workspace";

export default async function FactorDetailPage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  return <FactorDetailWorkspace name={name} />;
}
