import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { RunWorkbench } from "@/features/run-workbench/run-workbench";

export const metadata = { title: "运行概览" };

export default function RunOverviewPage() {
  return (
    <PageStack>
      <PageHeader title="运行概览"
        description="查看本人近期运行、已保存结果、服务健康与周期异常。"
        actionItems={[
          { href: "/tasks/runs", label: "打开运行控制台" },
          { href: "/quant/factors", label: "因子目录", variant: "outline" },
          { href: "/quant/strategies", label: "策略版本", variant: "outline" },
        ]}
      />
      <RunWorkbench />
    </PageStack>
  );
}
