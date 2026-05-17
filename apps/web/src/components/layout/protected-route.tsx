"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";

import { getLoginRedirectPath } from "@/features/auth/session-navigation";
import { useSession } from "@/features/auth/session-context";

type ProtectedRouteProps = {
  children: React.ReactNode;
};

export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { status } = useSession();

  useEffect(() => {
    if (status === "anonymous") {
      router.replace(getLoginRedirectPath(pathname, searchParams.toString()));
    }
  }, [pathname, router, searchParams, status]);

  if (status === "loading") {
    return (
      <div className="flex min-h-screen items-center justify-center px-6">
        <div className="rounded-lg border border-border bg-white p-6 text-sm text-muted-foreground shadow-panel">
          正在恢复安全会话...
        </div>
      </div>
    );
  }

  if (status === "anonymous") {
    return null;
  }

  return children;
}
