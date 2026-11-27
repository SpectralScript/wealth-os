import { FactorDetailWorkspace } from "@/features/factors/factor-detail-workspace";

export async function generateMetadata({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  return { title: `${name} · 因子详情` };
}

export default async function FactorDetailPage({ params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  return <FactorDetailWorkspace name={name} />;
}
