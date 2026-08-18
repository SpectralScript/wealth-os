import { FoundationCreationWorkspace } from "@/features/foundation/foundation-creation-workspace";

export default function NewQuantProjectPage() {
  return (
    <FoundationCreationWorkspace
      backHref="/quant/projects"
      boundary="量化项目必须固定数据、代码、参数和环境；运行结果不能自动成为投资决定。"
      description="建立量化目标、固定数据版本、候选方法和可比较运行范围。"
      title="创建量化项目"
    />
  );
}
