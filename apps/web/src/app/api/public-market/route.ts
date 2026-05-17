import { NextResponse } from "next/server";

import { fetchSinaPublicMarketOverview } from "@/lib/sina-public-market";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET() {
  try {
    const overview = await fetchSinaPublicMarketOverview();
    return NextResponse.json(overview, {
      headers: {
        "Cache-Control": "no-store",
      },
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : "公开行情暂不可用。";
    return NextResponse.json(
      {
        detail: message,
      },
      {
        status: 503,
        headers: {
          "Cache-Control": "no-store",
        },
      },
    );
  }
}
