import { Suspense } from "react";

import { DataWorkflow } from "./data-workflow";

export default function DataPage() {
  return (
    <Suspense fallback={null}>
      <DataWorkflow />
    </Suspense>
  );
}
