import { Suspense } from "react";

import { TradingWorkflow } from "./trading-workflow";

export default function TradingPage() {
  return (
    <Suspense fallback={null}>
      <TradingWorkflow />
    </Suspense>
  );
}
