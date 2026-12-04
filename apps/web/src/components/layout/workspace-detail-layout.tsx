"use client";

import type { ComponentProps, ReactNode } from "react";

import { DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { TabLevel } from "@/components/ui/tab-styles";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

const workspaceDetailInset = "px-3 sm:px-4";

export function WorkspaceDetailDialogContent(props: Omit<ComponentProps<typeof DialogContent>, "layout" | "size" | "className">) {
  return <DialogContent {...props} layout="custom" size="workspace"
    className="flex h-[calc(100dvh-1rem)] max-h-[calc(100dvh-1rem)] w-[calc(100%-1rem)] max-w-[104rem] min-w-0 flex-col gap-0 overflow-hidden p-0 sm:h-[calc(100dvh-1.5rem)] sm:max-h-[calc(100dvh-1.5rem)] sm:w-[calc(100%-1.5rem)]" />;
}

export function WorkspaceDetailHeader({ className, ...props }: ComponentProps<"div">) {
  return <div {...props} data-slot="workspace-detail-header"
    className={cn("shrink-0 border-b border-border bg-muted/30 py-2", workspaceDetailInset, className)} />;
}

export function WorkspaceDetailIdentity({ className, ...props }: ComponentProps<typeof DialogHeader>) {
  return <DialogHeader {...props} className={cn("flex-row flex-wrap items-center gap-x-3 gap-y-0.5", className)} />;
}

export function WorkspaceDetailTitle({ className, ...props }: ComponentProps<typeof DialogTitle>) {
  return <DialogTitle {...props} className={cn("text-lg leading-tight sm:text-xl", className)} />;
}

export function WorkspaceDetailDescription({ className, ...props }: ComponentProps<typeof DialogDescription>) {
  return <DialogDescription {...props} className={cn("text-xs", className)} />;
}

export function WorkspaceDetailTabs({ label, views, value, onValueChange, inline = false, children }: {
  label: string;
  views: readonly { value: string; label: string }[];
  value: string;
  onValueChange: (value: string) => void;
  inline?: boolean;
  children: ReactNode;
}) {
  return <Tabs value={value} onValueChange={onValueChange} activationMode="manual"
    className="flex min-h-0 min-w-0 flex-1 flex-col">
    <div className={cn("shrink-0", workspaceDetailInset, inline && "pt-2.5")}>
      <WorkspaceViewTabs label={label} views={views} level={inline ? undefined : 1} />
    </div>
    {children}
  </Tabs>;
}

export function WorkspaceDetailBody({ inline = false, className, ...props }: ComponentProps<"div"> & { inline?: boolean }) {
  return <div {...props} data-slot="workspace-detail-body"
    className={cn("min-w-0 py-4", workspaceDetailInset, !inline && "min-h-0 flex-1 overflow-y-auto overscroll-contain", className)} />;
}

export function WorkspaceViewTabs({ label, views, pageNavigation = false, level, className }: {
  label: string;
  views: readonly { value: string; label: string }[];
  pageNavigation?: boolean;
  level?: TabLevel;
  className?: string;
}) {
  return <TabsList aria-label={label} level={level}
    className={cn(pageNavigation && "xl:sticky xl:top-[var(--workspace-bar-height)] xl:z-[8] xl:bg-background", className)}>
    {views.map(({ value, label }) => <TabsTrigger key={value} value={value}>{label}</TabsTrigger>)}
  </TabsList>;
}
