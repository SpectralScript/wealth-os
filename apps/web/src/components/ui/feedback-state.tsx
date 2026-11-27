import type { ReactNode } from "react";
import Link from "next/link";

import { Button, type ButtonProps } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

export type EmptyStateActionItem = {
  href: string;
  label: string;
  variant?: ButtonProps["variant"];
};

type EmptyStateProps = {
  children?: ReactNode;
  title?: string;
  action?: ReactNode;
  actionsLabel?: string;
  actionItems?: EmptyStateActionItem[];
};

type LoadingStateProps = {
  children: ReactNode;
};

type EmptyActionGroupProps = {
  children: ReactNode;
  className?: string;
  label?: string;
};

export function EmptyActionGroup({
  children,
  className,
  label = "空态恢复路径",
}: EmptyActionGroupProps) {
  return (
    <div
      aria-label={label}
      className={cn("flex flex-col gap-2 sm:flex-row", className)}
      role="group"
    >
      {children}
    </div>
  );
}

export function EmptyState({
  action,
  actionsLabel = "空态恢复路径",
  actionItems,
  children,
  title = "暂无数据",
}: EmptyStateProps) {
  const actionContent = action ?? renderEmptyActionItems(actionItems, actionsLabel);

  return (
    <Empty className="border border-border bg-muted/20 p-5 md:p-6">
      <EmptyHeader>
        <EmptyTitle className="text-sm">{title}</EmptyTitle>
        {children ? <EmptyDescription>{children}</EmptyDescription> : null}
      </EmptyHeader>
      {actionContent ? <EmptyContent>{actionContent}</EmptyContent> : null}
    </Empty>
  );
}

function renderEmptyActionItems(actionItems: EmptyStateActionItem[] | undefined, label: string) {
  if (!actionItems || actionItems.length === 0) {
    return null;
  }

  return (
    <EmptyActionGroup label={label}>
      {actionItems.map((item, index) => (
        <Button
          asChild
          key={`${item.href}-${item.label}`}
          size="sm"
          variant={item.variant ?? (index === 0 ? "default" : "outline")}
        >
          <Link href={item.href}>{item.label}</Link>
        </Button>
      ))}
    </EmptyActionGroup>
  );
}

export function LoadingState({ children }: LoadingStateProps) {
  return (
    <div className="rounded-md border border-border bg-muted/20 p-4">
      <div className="flex items-center gap-3">
        <Skeleton className="size-2 rounded-full" />
        <span className="text-sm text-muted-foreground">{children}</span>
      </div>
    </div>
  );
}
