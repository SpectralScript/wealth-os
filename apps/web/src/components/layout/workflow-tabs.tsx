"use client";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";

export type WorkflowTabItem = {
  value: string;
  label: string;
  description?: string;
  content: React.ReactNode;
};

type WorkflowTabsProps = {
  items: WorkflowTabItem[];
  activeTab: string | null | undefined;
  defaultTab: string;
  header: {
    title: string;
    description: string;
  };
};

export function WorkflowTabs({ activeTab, defaultTab, header, items }: WorkflowTabsProps) {
  const selectedValue = items.some((item) => item.value === activeTab) ? activeTab : defaultTab;
  const selectedItem = items.find((item) => item.value === selectedValue) ?? items[0];

  return (
    <PageStack>
      <PageIntroCard
        description={header.description}
        testId="workflow-intro"
        title={header.title}
      />
      {selectedItem.content}
    </PageStack>
  );
}
