import { FoundationCreationWorkspace } from "@/features/foundation/foundation-creation-workspace";

export const metadata = { title: "创建量化项目" };

export default function NewQuantProjectPage() {
  return (
    <FoundationCreationWorkspace
      actionItems={[
        { href: "/quant/experiments", label: "查看实验与回测" },
        { href: "/quant/projects", label: "返回量化项目", variant: "outline" },
      ]}
      title="创建量化项目"
    />
  );
}
