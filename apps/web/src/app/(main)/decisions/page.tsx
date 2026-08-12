import type { Metadata } from "next";

import { DecisionsCenter } from "@/features/decisions/decisions-center";

export const metadata: Metadata = {
  title: "投资决策 | WealthOS",
};

export default function DecisionsPage() {
  return <DecisionsCenter />;
}
