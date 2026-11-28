import { ResearchDeskWorkspace } from "@/features/research/daily/research-desk";

export const metadata = { title: "日常研究" };

function uuid(value?: string | string[]) {
  return typeof value === "string" && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value) ? value : undefined;
}

export default async function DailyResearchPage({ searchParams }: {
  searchParams: Promise<{ project?: string | string[]; opportunity?: string | string[] }>;
}) {
  const { project, opportunity } = await searchParams;
  return <ResearchDeskWorkspace project={uuid(project)} opportunity={uuid(opportunity)} />;
}
