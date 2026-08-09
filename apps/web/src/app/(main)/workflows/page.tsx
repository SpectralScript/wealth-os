import type { Metadata } from "next";

import { WorkflowCenter } from "@/features/workflows/workflow-center";

export const metadata: Metadata = {
  title: "工作流运行中心 | WealthOS",
};

export default function WorkflowsPage() {
  return <WorkflowCenter />;
}
