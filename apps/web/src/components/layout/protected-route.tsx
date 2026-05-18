"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";

import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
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
        <Card className="shadow-panel">
          <CardContent className="p-6">
            <LoadingState>正在恢复安全会话...</LoadingState>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (status === "anonymous") {
    return null;
  }

  return children;
}
