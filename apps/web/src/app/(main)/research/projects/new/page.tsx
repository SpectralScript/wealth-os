import { FoundationCreationWorkspace } from "@/features/foundation/foundation-creation-workspace";

export default function NewResearchProjectPage() {
  return (
    <FoundationCreationWorkspace
      backHref="/research/projects"
      boundary="研究项目只能组织材料、证据、假设和人工结论，不能直接修改组合或产生订单。"
      description="建立研究问题、对象范围、材料边界、假设和结论版本。"
      title="创建研究项目"
    />
  );
}
