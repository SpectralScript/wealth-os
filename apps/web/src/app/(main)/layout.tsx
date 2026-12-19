import { StockLabelProvider } from "@/features/market/stock-label";
import { MainShell } from "@/components/layout/main-shell";
import { ProtectedRoute } from "@/components/layout/protected-route";
import { InstrumentMarketProvider } from "@/features/market/instrument-market-dialog";
import { MetricHistoryProvider } from "@/features/metrics/metric-history";

export default function MainLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <ProtectedRoute>
      <StockLabelProvider>
        <MetricHistoryProvider>
          <InstrumentMarketProvider>
            <MainShell>{children}</MainShell>
          </InstrumentMarketProvider>
        </MetricHistoryProvider>
      </StockLabelProvider>
    </ProtectedRoute>
  );
}
