"use client";

import { useRouter } from "next/navigation";

import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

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
};

export function WorkflowTabs({ activeTab, defaultTab, items }: WorkflowTabsProps) {
  const router = useRouter();
  const selectedValue = items.some((item) => item.value === activeTab) ? activeTab : defaultTab;
  const selectedItem = items.find((item) => item.value === selectedValue) ?? items[0];

  return (
    <div className="flex flex-col gap-5">
      <nav
        aria-label="工作流标签"
        className="flex flex-col gap-2 border-b border-border pb-4 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="min-w-0">
          <p className="text-sm font-semibold text-foreground">当前工作区</p>
          <p className="mt-1 text-sm leading-5 text-muted-foreground">{selectedItem.description}</p>
        </div>
        <Select
          onValueChange={(value) => {
            router.push(`?tab=${value}`);
          }}
          value={selectedItem.value}
        >
          <SelectTrigger aria-label="选择工作区" className="w-full sm:w-64">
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
      </nav>
      <div>{selectedItem.content}</div>
    </div>
  );
}
