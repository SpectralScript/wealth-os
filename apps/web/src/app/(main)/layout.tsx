import { Suspense } from "react";

import { MainShell } from "@/components/layout/main-shell";
import { ProtectedRoute } from "@/components/layout/protected-route";

export default function MainLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <Suspense fallback={null}>
      <ProtectedRoute>
        <MainShell>{children}</MainShell>
      </ProtectedRoute>
    </Suspense>
  );
}
