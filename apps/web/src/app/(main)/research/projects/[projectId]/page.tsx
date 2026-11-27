import { notFound } from "next/navigation";

import { ResearchProjectsWorkspace } from "@/features/research/research-projects-workspace";

const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;

export const metadata = { title: "研究项目详情" };

export default async function ResearchProjectPage({ params, searchParams }: {
  params: Promise<{ projectId: string }>;
  searchParams: Promise<{ evidence?: string | string[]; hypothesis?: string | string[]; conclusion?: string | string[]; event?: string | string[] }>;
}) {
  const [{ projectId }, { evidence, hypothesis, conclusion, event }] = await Promise.all([params, searchParams]);
  if (!uuid.test(projectId)) notFound();
  return (
    <ResearchProjectsWorkspace
      mode="detail"
      projectId={projectId}
      evidenceId={typeof evidence === "string" && uuid.test(evidence) ? evidence : undefined}
      conclusionId={typeof conclusion === "string" && uuid.test(conclusion) ? conclusion : undefined}
      eventId={typeof event === "string" && uuid.test(event) ? event : undefined}
      hypothesisId={typeof hypothesis === "string" && uuid.test(hypothesis) ? hypothesis : undefined}
    />
  );
}
