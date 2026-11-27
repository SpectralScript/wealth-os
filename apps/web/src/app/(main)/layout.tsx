import { MainShell } from "@/components/layout/main-shell";
import { ProtectedRoute } from "@/components/layout/protected-route";
import { InstrumentMarketProvider } from "@/features/market/instrument-market-dialog";

export default function MainLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <ProtectedRoute>
      <InstrumentMarketProvider>
        <MainShell>{children}</MainShell>
      </InstrumentMarketProvider>
    </ProtectedRoute>
  );
}
