import { getFoundationModuleDefinition, type FoundationModuleKey } from "@/components/layout/foundation-modules";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { EmptyState, type EmptyStateActionItem } from "@/components/ui/feedback-state";

const relatedWorkspaces: Partial<Record<FoundationModuleKey, EmptyStateActionItem>> = {
  research: { href: "/research/projects", label: "查看研究项目" },
  quant: { href: "/quant/experiments", label: "查看实验与回测" },
  portfolio: { href: "/decisions/proposals", label: "查看调整建议" },
  risk: { href: "/risk/exposures", label: "查看组合风险与暴露" },
  decisions: { href: "/decisions/records", label: "查看决策记录" },
  reviews: { href: "/reviews/decisions", label: "查看决策复盘" },
  settings: { href: "/settings/security", label: "查看账户与安全" },
  tasks: { href: "/tasks/runs", label: "查看程序运行" },
};

export function ModuleFoundationWorkspace({
  activeWorkspace,
  moduleKey,
}: {
  activeWorkspace?: string;
  moduleKey: FoundationModuleKey;
}) {
  const definition = getFoundationModuleDefinition(moduleKey);
  const active = definition.workspaces.find((workspace) => workspace.value === activeWorkspace);
  let related = relatedWorkspaces[moduleKey];
  if (moduleKey === "research" && activeWorkspace === "watchlists") {
    related = { href: "/quant/strategy-boards", label: "到策略看板跟踪标的" };
  }
  if (moduleKey === "reviews" && activeWorkspace === "attribution") {
    related = { href: "/portfolio/performance", label: "查看估值与绩效" };
  }
  if (moduleKey === "settings" && (activeWorkspace === "connections" || activeWorkspace === "onboarding")) {
    related = { href: "/data/sources", label: "管理数据源" };
  }

  return (
    <WorkspacePage title={active?.label ?? definition.title}>
      <EmptyState
        actionItems={[
          ...(related ? [related] : []),
          { href: "/home", label: "返回工作台", variant: "outline" },
        ]}
        title={moduleKey === "settings" && activeWorkspace === "preferences" ? "暂不支持自定义时区、币种和展示偏好" : "该功能暂未开放"}
      />
    </WorkspacePage>
  );
}
