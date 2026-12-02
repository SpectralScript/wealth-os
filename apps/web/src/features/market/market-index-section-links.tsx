import { ChartNoAxesCombined, Factory, Layers3, Network, Tags } from "lucide-react";

import { marketBoardSection, marketIndexSections, marketWorkspaces } from "@/components/layout/main-navigation";
import { PageSectionLinks } from "@/components/layout/page-section-links";

const sections = [
  { ...marketBoardSection, Icon: ChartNoAxesCombined },
  { ...marketIndexSections.industries, Icon: Factory },
  { ...marketIndexSections.themes, Icon: Tags },
  { ...marketIndexSections.clusters, Icon: Network },
  { ...marketIndexSections.groups, Icon: Layers3 },
].map(({ Icon, ...section }) => ({ ...section, icon: <Icon aria-hidden="true" className="hidden size-4 shrink-0 lg:block" /> }));

export function MarketIndexSectionLinks({ activeHref = marketBoardSection.href, onNavigate }: {
  activeHref?: string;
  onNavigate?: (href: string) => boolean;
}) {
  return <PageSectionLinks variant="tabs" label={`${marketWorkspaces.indices.label}分类`}
    items={sections} activeHref={activeHref} onNavigate={onNavigate}
    className="[&_ul]:border-b-0 [&_a]:data-[state=active]:after:bottom-0 max-sm:[&_ul]:justify-between max-sm:[&_a]:px-1" />;
}
