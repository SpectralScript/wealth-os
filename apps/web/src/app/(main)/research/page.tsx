import { Suspense } from "react";

import { ResearchWorkflow } from "./research-workflow";

export default function ResearchPage() {
  return (
    <Suspense fallback={null}>
      <ResearchWorkflow />
    </Suspense>
  );
}
