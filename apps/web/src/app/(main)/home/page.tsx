import type { Metadata } from "next";

import { FoundationHomeWorkspace } from "@/features/foundation/foundation-home-workspace";

export const metadata: Metadata = {
  title: "工作台 | WealthOS",
};

export default function HomePage() {
  return <FoundationHomeWorkspace />;
}
