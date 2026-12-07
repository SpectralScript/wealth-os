import { BookOpen, ChartNoAxesCombined, GitCompareArrows, ListFilter } from "lucide-react";
import type { ReactNode } from "react";

import { PageSectionLinks } from "@/components/layout/page-section-links";
import { WorkspaceBoardFrame } from "@/components/layout/workspace-board-layout";

const navigation = [
  { href: "/quant/factors", label: "因子目录", icon: <ListFilter aria-hidden="true" className="mr-1.5 size-4" /> },
  { href: "/quant/factors/research", label: "研究卡片", icon: <BookOpen aria-hidden="true" className="mr-1.5 size-4" /> },
  { href: "/quant/factors/correlations", label: "相关性", icon: <ChartNoAxesCombined aria-hidden="true" className="mr-1.5 size-4" /> },
  { href: "/quant/factors/compare", label: "固定评估比较", icon: <GitCompareArrows aria-hidden="true" className="mr-1.5 size-4" /> },
] as const;

export function FactorWorkspaceFrame({ active, title, description, actions, children }: {
  active: (typeof navigation)[number]["href"]; title: string; description?: string;
  actions?: ReactNode; children: ReactNode;
}) {
  return <WorkspaceBoardFrame title={title} description={description} actions={actions}
    navigation={<PageSectionLinks label="因子工作区" variant="tabs" items={navigation} activeHref={active} />}>
    {children}
  </WorkspaceBoardFrame>;
}
