"use client";

import { useRouter } from "next/navigation";

import { Card, CardContent } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";

export type WorkflowTabItem = {
  value: string;
  label: string;
  description: string;
  content: React.ReactNode;
};

type WorkflowTabsProps = {
  items: WorkflowTabItem[];
  activeTab: string | null | undefined;
  defaultTab: string;
  header: {
    badge: string;
    title: string;
    description: string;
    tone?: StatusTone;
  };
};

export function WorkflowTabs({ activeTab, defaultTab, header, items }: WorkflowTabsProps) {
  const router = useRouter();
  const selectedValue = items.some((item) => item.value === activeTab) ? activeTab : defaultTab;
  const selectedItem = items.find((item) => item.value === selectedValue) ?? items[0];

  return (
    <>
      <Card className="mb-6 bg-card/90 shadow-panel" data-testid="workflow-intro">
        <CardContent className="p-6">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0">
              <StatusPill tone={header.tone ?? "degraded"}>{header.badge}</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">{header.title}</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                {header.description}
              </p>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">
                {selectedItem.description}
              </p>
            </div>
            <div className="w-full shrink-0 lg:w-64">
              <p className="mb-2 text-xs font-medium text-muted-foreground">工作区</p>
              <Select
                onValueChange={(value) => {
                  router.push(`?tab=${value}`);
                }}
                value={selectedItem.value}
              >
                <SelectTrigger aria-label="选择工作区" className="w-full">
                  <SelectValue placeholder="选择工作区" />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {items.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardContent>
      </Card>
      <div>{selectedItem.content}</div>
    </>
  );
}
