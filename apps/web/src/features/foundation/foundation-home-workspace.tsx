import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { RunWorkbench } from "@/features/run-workbench/run-workbench";

export function FoundationHomeWorkspace() {
  return (
    <PageStack>
      <PageIntroCard
        title="运行工作台"
        description="查看最近的因子评估、策略结果与运行问题，回到原记录继续处理。"
        actionItems={[
          { href: "/tasks/runs", label: "运行控制台" },
          { href: "/quant/factors", label: "因子目录" },
          { href: "/quant/strategies", label: "策略目录" },
        ]}
      />
      <RunWorkbench />
    </PageStack>
  );
}
