import { InstrumentDetailPage } from "@/features/market/instrument-detail-page";

type InstrumentRoutePageProps = {
  params: Promise<{
    marketCode: string;
    symbol: string;
  }>;
};

export async function generateMetadata({ params }: InstrumentRoutePageProps) {
  const { symbol } = await params;
  return { title: `${symbol} · 标的详情` };
}

export default async function InstrumentRoutePage({ params }: InstrumentRoutePageProps) {
  const { marketCode, symbol } = await params;

  return (
    <InstrumentDetailPage
      marketCode={marketCode}
      symbol={symbol}
    />
  );
}
