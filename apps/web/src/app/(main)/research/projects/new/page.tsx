import { ResearchProjectsWorkspace } from "@/features/research/research-projects-workspace";

export const metadata = { title: "新建研究项目" };

export default function NewResearchProjectPage() {
  return <ResearchProjectsWorkspace mode="create" />;
}
