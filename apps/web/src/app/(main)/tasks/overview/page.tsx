import { WorkspacePage } from "@/components/layout/workspace-page";
import { RunWorkbench } from "@/features/run-workbench/run-workbench";

export const metadata = { title: "运行概览" };

export default function RunOverviewPage() {
  return (
    <WorkspacePage title="运行概览"
        description="查看本人近期运行、已保存结果和服务健康。"
        actionItems={[
          { href: "/tasks/runs", label: "打开运行控制台" },
          { href: "/tasks/search", label: "查找运行", variant: "outline" },
        ]}
    >
      <RunWorkbench />
    </WorkspacePage>
  );
}
