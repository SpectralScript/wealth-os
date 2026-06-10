"use client";

import { usePathname, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";

import { EmptyState } from "@/components/ui/feedback-state";

import { getLoginRedirectPath } from "./session-navigation";

type LoginRequiredStateProps = {
  children: ReactNode;
};

export function LoginRequiredState({ children }: LoginRequiredStateProps) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const loginHref = getLoginRedirectPath(pathname ?? "/dashboard", searchParams?.toString() ?? "");

  return (
    <EmptyState
      actionItems={[
        { href: loginHref, label: "登录系统" },
        { href: "/dashboard", label: "返回今日总览", variant: "outline" },
      ]}
      actionsLabel="登录恢复路径"
      title="需要登录"
    >
      {children}
    </EmptyState>
  );
}
