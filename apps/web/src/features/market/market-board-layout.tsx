import type { ReactNode } from "react";

import { marketIndexSections, marketWorkspaces } from "@/components/layout/main-navigation";
import { WorkspaceBoardFrame } from "@/components/layout/workspace-board-layout";

import { MarketIndexSectionLinks } from "./market-index-section-links";

export {
  WorkspaceBoardFrame as MarketWorkspaceFrame,
  WorkspaceBoardHeader as MarketBoardHeader,
  WorkspaceBoardHighlights as MarketBoardHighlights,
  WorkspaceBoardName as MarketBoardName,
  WorkspaceBoardNotice as MarketBoardNotice,
} from "@/components/layout/workspace-board-layout";

const descriptions = {
  market: "A 股宽基、市场风格与海外资产行情",
  industries: "申万行业分类、收益与成分股广度",
  themes: "题材指数、成分与相对中证全指的表现",
  clusters: "基于走势相似度识别沪深 A 股联动群组",
  groups: "维护股票成分，跟踪自编板块指数",
};

export function MarketBoardsPage({ section = "market", actions, showSections = true, onNavigate, children }: {
  section?: keyof typeof descriptions;
  actions?: ReactNode;
  showSections?: boolean;
  onNavigate?: (href: string) => boolean;
  children: ReactNode;
}) {
  const current = section === "market" ? marketWorkspaces.indices : marketIndexSections[section];
  return <WorkspaceBoardFrame title={current.label} description={descriptions[section]} actions={actions}
    navigation={showSections ? <MarketIndexSectionLinks activeHref={current.href} onNavigate={onNavigate} /> : undefined}>
    {children}
  </WorkspaceBoardFrame>;
}

const breadthItems = [
  { label: "上涨", fill: "bg-market-rise", text: "text-market-rise" },
  { label: "平盘", fill: "bg-muted-foreground/45", text: "text-muted-foreground" },
  { label: "下跌", fill: "bg-market-fall", text: "text-market-fall" },
] as const;

export function MarketBoardBreadth({ label, changes }: { label: string; changes: (number | null | undefined)[] }) {
  const counts = [0, 0, 0];
  for (const change of changes) {
    if (change != null && Number.isFinite(change)) counts[change > 0 ? 0 : change < 0 ? 2 : 1] += 1;
  }
  if (!counts.some(Boolean)) return null;
  return <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-border/65 bg-muted/20 px-[var(--card-inset,var(--panel-inset))] py-2.5 text-xs tabular-nums">
    <span className="font-medium text-foreground">{label}</span>
    <div aria-hidden="true" className="order-last flex h-1 w-full overflow-hidden rounded-full bg-muted sm:order-none sm:h-1.5 sm:w-28">
      {breadthItems.map(({ label, fill }, index) => counts[index] > 0 ? <span key={label} className={fill} style={{ flexGrow: counts[index] }} /> : null)}
    </div>
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      {breadthItems.map(({ label, text }, index) => <span key={label} className={text}>{label} <strong className="font-semibold">{counts[index]}</strong></span>)}
      {changes.length > counts[0] + counts[1] + counts[2] ? <span className="text-muted-foreground">缺失 {changes.length - counts[0] - counts[1] - counts[2]}</span> : null}
    </div>
  </div>;
}
