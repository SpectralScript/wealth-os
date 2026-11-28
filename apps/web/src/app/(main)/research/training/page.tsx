import { TrainingWorkspace } from "@/features/research/training/training-workspace";

export const metadata = { title: "个人研究训练" };

export default async function TrainingPage({ searchParams }: {
  searchParams: Promise<{ project?: string | string[]; attempt?: string | string[] }>;
}) {
  const { project, attempt } = await searchParams;
  const uuid = (value: string | string[] | undefined) => typeof value === "string"
    && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(value) ? value : undefined;
  return <TrainingWorkspace project={uuid(project)} attempt={uuid(attempt)} />;
}
