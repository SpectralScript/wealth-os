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
import { Inbox, LoaderCircle } from "lucide-react";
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
  inline?: boolean;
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
      className={cn("flex flex-col gap-2 sm:flex-row sm:flex-wrap items-center justify-center", className)}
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
    <Empty className="w-full gap-3 rounded-lg border border-border bg-muted/30 px-4 py-7 sm:px-6 sm:py-8">
      <EmptyHeader>
        <Inbox aria-hidden className="mb-1 size-6 text-muted-foreground" />
        <EmptyTitle className="text-[0.9375rem] font-semibold leading-snug">{title}</EmptyTitle>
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

export function LoadingState({ children, inline = false }: LoadingStateProps) {
  return (
    <div role="status" className={cn("flex min-w-0 items-center gap-2 text-sm text-muted-foreground", !inline && "w-full rounded-md border border-border bg-muted/25 px-4 py-3")}>
      <LoaderCircle className="size-4 shrink-0 text-primary motion-safe:animate-spin" aria-hidden="true" />
      <span className="min-w-0 [overflow-wrap:anywhere]">{children}</span>
    </div>
  );
}
