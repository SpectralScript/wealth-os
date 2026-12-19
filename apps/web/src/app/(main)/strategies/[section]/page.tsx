import { notFound } from "next/navigation";
import { StrategyCenter } from "@/features/strategy-center/workspace";
import { sections } from "@/features/strategy-center/model";

type Props = {
  params: Promise<{ section: string }>;
  searchParams: Promise<{ id?: string; code?: string; symbol?: string }>;
};
export async function generateMetadata({ params }: Props) {
  const { section } = await params;
  return { title: sections.find((item) => item.key === section)?.label ?? "策略中心" };
}
export default async function CenterPage({ params, searchParams }: Props) {
  const { section } = await params;
  const item = sections.find((entry) => entry.key === section);
  if (!item) notFound();
  const { id, code, symbol } = await searchParams;
  return (
    <StrategyCenter
      symbol={typeof symbol === "string" ? symbol : undefined}
      key={[section, id, code, symbol].join("/")}
      section={item}
      id={id}
      code={code}
    />
  );
}
