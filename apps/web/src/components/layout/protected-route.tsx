"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect } from "react";

import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { getLoginRedirectPath } from "@/features/auth/session-navigation";
import { useSession } from "@/features/auth/session-context";

type ProtectedRouteProps = {
  children: React.ReactNode;
};

export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { status } = useSession();

  if (status === "loading") {
    return <SessionTransition>正在恢复会话…</SessionTransition>;
  }

  if (status === "anonymous") {
    return (
      <SessionTransition>
        正在前往登录页…
        <Suspense fallback={null}><LoginRedirect /></Suspense>
      </SessionTransition>
    );
  }

  return children;
}

function SessionTransition({ children }: { children: React.ReactNode }) {
  return (
    <main className="flex min-h-screen items-center justify-center px-6">
      <Card className="shadow-panel">
        <CardContent className="p-6" role="status">
          <LoadingState>{children}</LoadingState>
        </CardContent>
      </Card>
    </main>
  );
}

function LoginRedirect() {
  const pathname = usePathname();
  const router = useRouter();
  const search = useSearchParams().toString();

  useEffect(() => {
    router.replace(getLoginRedirectPath(pathname, search));
  }, [pathname, router, search]);

  return null;
}
