import type { Metadata } from "next";

import { ModuleFoundationWorkspace } from "@/features/foundation/module-foundation-workspace";

export const metadata: Metadata = {
  title: "投资决策 | WealthOS",
};

export default function DecisionsPage() {
  return <ModuleFoundationWorkspace moduleKey="decisions" />;
}
