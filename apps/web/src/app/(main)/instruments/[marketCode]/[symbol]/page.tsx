import { InstrumentDetailPage } from "@/features/market/instrument-detail-page";

type InstrumentRoutePageProps = {
  params: Promise<{
    marketCode: string;
    symbol: string;
  }>;
};

export default async function InstrumentRoutePage({ params }: InstrumentRoutePageProps) {
  const { marketCode, symbol } = await params;

  return (
    <InstrumentDetailPage
      marketCode={decodeURIComponent(marketCode)}
      symbol={decodeURIComponent(symbol)}
    />
  );
}
